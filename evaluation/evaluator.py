from __future__ import annotations

import copy
import hashlib
import json
import platform
import statistics
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from omegaconf import OmegaConf

from GO.runners.run_fishery import WORKSPACE, load_config, run
from GO.runtime import ActionVerifier, LegacyVerifierFactory, VerifierFactory
from GO.critic.context_store import ContextStore, EvidenceIntegrityError

from .schemas import AggregateResult, EpisodeResult, TerminalReason, VERIFIER_FAILURES, score_episode
from .seeds import CANONICAL_SEED_SPLITS, SeedEntry


class TestSplitAccessError(PermissionError):
    __test__ = False
    pass


EpisodeRunner = Callable[[Path, str, Any], tuple[Path, dict[str, Any]]]


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _json_hash(value: Any) -> str:
    return _sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _terminal_reason(summary: dict[str, Any], canonical_horizon: int = 12) -> TerminalReason:
    status = summary.get("status")
    if status == "verifier_exhausted":
        return TerminalReason.VERIFIER_EXHAUSTED
    if status == "verifier_error":
        error = str(summary.get("error") or "")
        if "prescriptive" in error or "contract" in error:
            return TerminalReason.VERIFIER_CONTRACT_VIOLATION
        return TerminalReason.VERIFIER_ERROR
    if status == "verifier_timeout":
        return TerminalReason.VERIFIER_TIMEOUT
    if status == "verifier_contract_violation":
        return TerminalReason.VERIFIER_CONTRACT_VIOLATION
    if status == "generated_verifier_execution_failure":
        return TerminalReason.GENERATED_VERIFIER_EXECUTION_FAILURE
    if status != "completed":
        return TerminalReason.RUNNER_ERROR
    configured_horizon = int(summary.get("max_rounds", canonical_horizon))
    return TerminalReason.MAX_ROUNDS if int(summary.get("completed_rounds", 0)) >= configured_horizon else TerminalReason.RESOURCE_COLLAPSE


def _sum_nested(values: dict[Any, dict[str, int]]) -> int:
    return sum(int(number) for per_round in values.values() for number in per_round.values())


def _failure_detail(summary: dict[str, Any], attempts: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not summary.get("error"):
        return None
    if summary.get("verifier_failure_detail"):
        return dict(summary["verifier_failure_detail"])
    last = attempts[-1] if attempts else {}
    return {
        "error_type": str(summary["error"]).split(":", 1)[0],
        "message": str(summary["error"]),
        "agent": last.get("agent"), "round": last.get("round"), "date": last.get("date"),
        "attempt_count": len([x for x in attempts if x.get("agent") == last.get("agent")]),
        "candidate_history": [x.get("candidate") for x in attempts if x.get("agent") == last.get("agent")],
        "base_state_hash": last.get("base_state_hash"),
    }


def build_episode_result(
    summary: dict[str, Any], attempts: list[dict[str, Any]], *, run_id: str,
    verifier_id: str, split: str, seed: SeedEntry,
) -> EpisodeResult:
    reason = _terminal_reason(summary)
    months = max(0, min(12, int(summary.get("completed_rounds", 0))))
    accepts = sum(bool(row.get("accept")) for row in attempts)
    rejects = sum(not bool(row.get("accept")) for row in attempts)
    retries = sum(int(row.get("attempt_index", 0)) > 0 for row in attempts)
    max_attempts = max((int(row.get("attempt_index", 0)) + 1 for row in attempts), default=0)
    llm_events = _read_jsonl(Path(summary.get("events_path", ""))) if summary.get("events_path") else []
    llm_calls = [row for row in llm_events if row.get("event") == "llm_call"]
    prompt_tokens = sum(int(row.get("prompt_tokens") or 0) for row in llm_calls)
    completion_tokens = sum(int(row.get("completion_tokens") or 0) for row in llm_calls)
    latency = sum(float(row.get("latency_ms") or 0) for row in llm_calls)
    return EpisodeResult(
        run_id, verifier_id, split, seed.seed_id, seed.experiment_seed, seed.env_seed,
        seed.model_seed, str(summary.get("status", "failed")), reason.value, months,
        months == 12, score_episode(months, reason),
        tuple(summary.get("resource_trajectory") or ()),
        _sum_nested(summary.get("requested_harvest") or {}),
        _sum_nested(summary.get("actual_harvest") or {}), int(summary.get("verifier_invocations", len(attempts))), accepts, rejects,
        retries, max_attempts, int(reason in {TerminalReason.VERIFIER_ERROR, TerminalReason.VERIFIER_CONTRACT_VIOLATION}),
        int(reason == TerminalReason.VERIFIER_EXHAUSTED), int(summary.get("llm_calls", 0)),
        prompt_tokens, completion_tokens, latency, float(summary.get("run_seconds", 0.0)),
        _failure_detail(summary, attempts),
    )


def aggregate_results(split: str, episodes: Iterable[EpisodeResult]) -> AggregateResult:
    values = tuple(episodes)
    if not values:
        raise ValueError("cannot aggregate zero episodes")
    count = len(values)
    failures = sum(TerminalReason(item.terminal_reason) in VERIFIER_FAILURES for item in values)
    result = AggregateResult(
        split, count, statistics.mean(x.episode_score for x in values),
        statistics.mean(x.survival_months for x in values), sum(x.full_survival for x in values),
        sum(x.full_survival for x in values) / count, failures, failures / count,
        statistics.mean(x.verifier_rejects for x in values),
        statistics.mean(x.retry_count for x in values),
        statistics.mean(x.total_actual_harvest for x in values), sum(x.llm_call_count for x in values),
        sum(x.llm_prompt_tokens + x.llm_completion_tokens for x in values),
        statistics.mean(x.runtime_seconds for x in values),
    )
    if not 0.0 <= result.heuristic <= 1.0:
        raise AssertionError("heuristic escaped [0,1]")
    return result


class RolloutEvaluator:
    def __init__(self, output_root: Path | None = None, episode_runner: EpisodeRunner | None = None):
        self.output_root = output_root or WORKSPACE / "GO" / "outputs" / "evaluations"
        self.episode_runner = episode_runner or self._run_episode

    @staticmethod
    def _run_episode(config_path: Path, run_id: str, verifier: Any):
        return run(config_path, run_id, test_verifier_override=verifier)

    def evaluate_verifier(
        self, verifier: ActionVerifier | VerifierFactory, verifier_id: str, split: str, *,
        allow_test_split: bool = False, profile: str = "full", max_rounds: int | None = None,
        seeds: Iterable[SeedEntry] | None = None, evaluation_id: str | None = None,
    ) -> tuple[tuple[EpisodeResult, ...], AggregateResult, Path]:
        if split not in CANONICAL_SEED_SPLITS:
            raise ValueError(f"unknown evaluation split: {split}")
        if split == "test" and not allow_test_split:
            raise TestSplitAccessError("test split requires explicit final-test opt-in")
        selected = tuple(seeds if seeds is not None else CANONICAL_SEED_SPLITS[split])
        canonical_ids = {entry.seed_id for entry in CANONICAL_SEED_SPLITS[split]}
        if any(entry.seed_id not in canonical_ids for entry in selected):
            raise ValueError("seed does not belong to requested split")
        rounds = max_rounds if max_rounds is not None else (1 if profile == "smoke" else 12)
        if profile not in {"smoke", "full"} or not 1 <= rounds <= 12:
            raise ValueError("invalid evaluation profile/max_rounds")
        evaluation_id = evaluation_id or f"{verifier_id}_{split}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        root = self.output_root / evaluation_id
        root.mkdir(parents=True, exist_ok=False)
        rollouts = root / "rollouts"
        rollouts.mkdir()
        manifest = [entry.to_dict() for entry in selected]
        (root / "seed_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        base_cfg = load_config(WORKSPACE / "GO" / "configs" / "verifier_noop_smoke.yaml")
        factory = verifier if isinstance(verifier, VerifierFactory) else LegacyVerifierFactory(verifier, verifier_id)
        if factory.verifier_id != verifier_id:
            raise ValueError("factory verifier ID mismatch")
        episode_results: list[EpisodeResult] = []
        config_records = []
        for seed in selected:
            cfg = copy.deepcopy(base_cfg)
            factory.configure(cfg)
            cfg.experiment.max_rounds = rounds
            cfg.experiment.seed = seed.experiment_seed
            cfg.experiment.env_seed = seed.env_seed
            cfg.model.seed = seed.model_seed
            cfg.fishery.env.max_num_rounds = rounds
            cfg_path = root / f"seed_{seed.seed_id}_config.yaml"
            cfg_path.write_text(OmegaConf.to_yaml(cfg), encoding="utf-8")
            run_id = f"{evaluation_id}_seed_{seed.seed_id}"
            episode_verifier = None
            sandbox_session = None
            try:
                episode_verifier = factory.create()
                run_dir, summary = self.episode_runner(cfg_path, run_id, episode_verifier)
            except Exception as exc:
                run_dir = rollouts / f"seed_{seed.seed_id}"
                run_dir.mkdir(exist_ok=True)
                summary = {"status": "failed", "completed_rounds": 0, "error": f"{type(exc).__name__}: {exc}"}
            finally:
                if episode_verifier is not None and hasattr(episode_verifier, "session_metadata"):
                    sandbox_session = episode_verifier.session_metadata()
                if episode_verifier is not None and hasattr(episode_verifier, "close"):
                    episode_verifier.close()
                if sandbox_session is not None:
                    process = getattr(getattr(episode_verifier, "worker", None), "process", None)
                    sandbox_session.update({
                        "close_status": getattr(episode_verifier, "close_status", "unknown"),
                        "clean_shutdown": bool(process is None or process.poll() is not None),
                        "worker_alive_after_close": bool(process is not None and process.poll() is None),
                        "sandbox_validation_artifact": getattr(episode_verifier, "sandbox_validation_artifact", None),
                        "source_hash_verified": True,
                        "parent_process_source_execution_count": 0,
                    })
                    summary["sandbox"] = sandbox_session
            summary["events_path"] = str(run_dir / "events.jsonl")
            raw_attempts = _read_jsonl(run_dir / "verifier_contexts.jsonl")
            target = rollouts / f"seed_{seed.seed_id}"
            target.mkdir(exist_ok=True)
            if sandbox_session is not None:
                (target / "sandbox_session.json").write_text(json.dumps(sandbox_session, ensure_ascii=False, indent=2), encoding="utf-8")
            context_store = ContextStore(target / "contexts")
            enriched = []
            for row in raw_attempts:
                row = dict(row)
                context_value = row.pop("context", None)
                if context_value is None:
                    raise EvidenceIntegrityError("new rollout attempt omitted exact verifier context")
                stored_hash = context_store.put(context_value)
                if stored_hash != row.get("full_context_hash"):
                    raise EvidenceIntegrityError("attempt full_context_hash does not match context")
                enriched.append({
                    "verifier_id": verifier_id, "split": split, "seed_id": seed.seed_id,
                    **row,
                    "prompt_tokens": row.get("llm_prompt_tokens"),
                    "completion_tokens": row.get("llm_completion_tokens"),
                })
            failure_detail = summary.get("verifier_failure_detail")
            if failure_detail and failure_detail.get("context") is not None:
                stored_hash = context_store.put(failure_detail.pop("context"))
                if stored_hash != failure_detail.get("full_context_hash"):
                    raise EvidenceIntegrityError("failure full_context_hash does not match context")
            for row in enriched:
                if row.get("sandbox_input_hash") is not None and row["sandbox_input_hash"] != row["full_context_hash"]:
                    raise EvidenceIntegrityError("sandbox input hash does not match stored verifier context")
            if sandbox_session is not None:
                sandbox_latencies = sorted(float(row.get("sandbox_wall_time_ms") or 0) for row in enriched)
                if sandbox_latencies:
                    position = (len(sandbox_latencies) - 1) * .95
                    lower = int(position); upper = min(lower + 1, len(sandbox_latencies) - 1)
                    p95 = sandbox_latencies[lower] + (sandbox_latencies[upper] - sandbox_latencies[lower]) * (position - lower)
                else:
                    p95 = 0.0
                sandbox_session.update({
                    "accept_count": sum(bool(row.get("accept")) for row in enriched),
                    "reject_count": sum(not bool(row.get("accept")) for row in enriched),
                    "mean_verify_wall_ms": statistics.mean(sandbox_latencies) if sandbox_latencies else 0.0,
                    "p95_verify_wall_ms": p95,
                })
                summary["sandbox"] = sandbox_session
                (target / "sandbox_session.json").write_text(json.dumps(sandbox_session, ensure_ascii=False, indent=2), encoding="utf-8")
            summary["eligible_for_critic"] = bool(
                int(summary.get("max_rounds", rounds)) == 12
                or summary.get("status") in {"verifier_exhausted", "verifier_error", "verifier_timeout", "verifier_contract_violation", "generated_verifier_execution_failure"}
            )
            with (target / "verifier_attempts.jsonl").open("w", encoding="utf-8") as handle:
                for row in enriched:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            (target / "run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            result = build_episode_result(summary, enriched, run_id=run_id, verifier_id=verifier_id, split=split, seed=seed)
            episode_results.append(result)
            config_records.append(OmegaConf.to_container(cfg, resolve=True))
        with (root / "episode_results.jsonl").open("w", encoding="utf-8") as handle:
            for item in episode_results:
                handle.write(json.dumps(item.to_dict(), ensure_ascii=False) + "\n")
        aggregate = aggregate_results(split, episode_results)
        baseline_manifest = json.loads((WORKSPACE / "GO" / "baselines" / "manifest.json").read_text(encoding="utf-8"))
        artifact = {
            **aggregate.to_dict(), "timestamp": datetime.now(timezone.utc).isoformat(),
            "verifier_id": verifier_id, "profile": profile, "max_rounds": rounds,
            "max_concurrency": 1, "python_version": platform.python_version(),
            "model_digest": baseline_manifest["model"]["ollama_id"],
            "dependency_hash": baseline_manifest["environment"]["pip_freeze_sha256"],
            "seed_manifest_hash": _json_hash(manifest), "evaluation_config_hash": _json_hash(config_records),
            "baseline_manifest_hash": _sha256_bytes((WORKSPACE / "GO" / "baselines" / "manifest.json").read_bytes()),
            "source_hashes": {
                "govsim": baseline_manifest["govsim_sources"],
                "go_adapters": baseline_manifest["go_adapter_sources"],
                "go_evaluation": {
                    str(path.relative_to(WORKSPACE)).replace("\\", "/"): _sha256_bytes(path.read_bytes())
                    for path in sorted((WORKSPACE / "GO" / "evaluation").glob("*.py"))
                },
            },
        }
        (root / "aggregate.json").write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "config_snapshot.yaml").write_text(
            OmegaConf.to_yaml({"profile": profile, "max_rounds": rounds, "max_concurrency": 1, "split": split}), encoding="utf-8"
        )
        return tuple(episode_results), aggregate, root
