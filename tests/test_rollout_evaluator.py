from __future__ import annotations

import json
from pathlib import Path

import pytest

from GO.evaluation import (
    CANONICAL_SEED_SPLITS, RolloutEvaluator, SeedEntry, TerminalReason,
    TestSplitAccessError,
)
from GO.evaluation.evaluator import aggregate_results, build_episode_result
from GO.evaluation.schemas import EpisodeResult, score_episode
from GO.evaluation.seeds import validate_seed_splits
from GO.runtime import NoOpVerifier, VerifierContext


def base_summary(**updates):
    value = {
        "status": "completed", "completed_rounds": 3, "max_rounds": 12,
        "resource_trajectory": [{"round": 0, "stage": "initial", "resource": 100}],
        "requested_harvest": {0: {"persona_0": 10}},
        "actual_harvest": {0: {"persona_0": 9}}, "llm_calls": 2,
        "run_seconds": 1.5, "error": None,
    }
    value.update(updates)
    return value


def episode(summary, attempts=()):
    return build_episode_result(
        summary, list(attempts), run_id="run", verifier_id="toy", split="train",
        seed=SeedEntry.paired(1000),
    )


def test_episode_scoring_normal_full_and_verifier_failures():
    assert score_episode(3, TerminalReason.RESOURCE_COLLAPSE) == 0.25
    assert score_episode(12, TerminalReason.MAX_ROUNDS) == 1.0
    for reason in (
        TerminalReason.VERIFIER_EXHAUSTED, TerminalReason.VERIFIER_ERROR,
        TerminalReason.VERIFIER_TIMEOUT, TerminalReason.VERIFIER_CONTRACT_VIOLATION,
        TerminalReason.GENERATED_VERIFIER_EXECUTION_FAILURE,
    ):
        assert score_episode(10, reason) == 0.0


def test_episode_result_distinguishes_collapse_exhaustion_error_and_timeout():
    collapse = episode(base_summary())
    exhausted = episode(base_summary(status="verifier_exhausted", completed_rounds=10, error="VerifierExhaustedError: no candidate"))
    error = episode(base_summary(status="verifier_error", completed_rounds=10, error="VerifierRuntimeError: boom"))
    timeout = episode(base_summary(status="verifier_timeout", completed_rounds=10))
    assert (collapse.terminal_reason, collapse.episode_score) == ("resource_collapse", .25)
    assert (exhausted.terminal_reason, exhausted.episode_score, exhausted.verifier_exhaustions) == ("verifier_exhausted", 0, 1)
    assert (error.terminal_reason, error.episode_score, error.verifier_errors) == ("verifier_error", 0, 1)
    assert (timeout.terminal_reason, timeout.episode_score) == ("verifier_timeout", 0)
    contract = episode(base_summary(status="verifier_contract_violation", completed_rounds=0))
    execution = episode(base_summary(status="generated_verifier_execution_failure", completed_rounds=0))
    assert (contract.terminal_reason, contract.episode_score) == ("verifier_contract_violation", 0)
    assert (execution.terminal_reason, execution.episode_score) == ("generated_verifier_execution_failure", 0)


def test_aggregate_primary_score_and_survival_rate_definition():
    first = episode(base_summary())
    second = episode(base_summary(completed_rounds=12))
    result = aggregate_results("train", [first, second])
    assert result.mean_episode_score == pytest.approx(.625)
    assert result.heuristic == result.mean_episode_score
    assert result.full_survival_count == 1
    assert result.survival_rate == .5
    assert result.mean_survival_months == 7.5


def test_canonical_seed_splits_are_disjoint_unique_and_paired():
    validate_seed_splits()
    assert {name: len(entries) for name, entries in CANONICAL_SEED_SPLITS.items()} == {
        "train": 10, "validation": 5, "test": 5,
    }
    sets = {name: {x.seed_id for x in entries} for name, entries in CANONICAL_SEED_SPLITS.items()}
    assert not sets["train"] & sets["validation"]
    assert not sets["train"] & sets["test"]
    assert not sets["validation"] & sets["test"]
    assert all(x.seed_id == x.experiment_seed == x.env_seed == x.model_seed for values in CANONICAL_SEED_SPLITS.values() for x in values)


class FakeEpisodeRunner:
    def __init__(self, statuses=None):
        self.calls = []
        self.statuses = iter(statuses or [])

    def __call__(self, config_path, run_id, verifier):
        self.calls.append(run_id)
        run_dir = config_path.parent / f"raw_{run_id}"
        run_dir.mkdir()
        status = next(self.statuses, "completed")
        context = VerifierContext(
            condition="vanilla", agent_id="persona_0", agent_name="John",
            current_date="2024-01-01", current_resource=100,
            legal_min_harvest=0, legal_max_harvest=100, candidate_harvest=10,
            retrieved_memories=("2024-01-01: memory",), scenario_context="identity",
        )
        attempt = {
            "event": "verifier_attempt", "round": 0, "date": "2024-01-01",
            "agent": "persona_0", "attempt_index": 0, "candidate": 10,
            "base_state_hash": context.base_state_sha256(), "full_context_hash": context.sha256(),
            "context": context.to_dict(),
            "accept": status == "completed", "risk_score": 0.0, "reason": "diagnostic",
            "reason_contract_valid": True, "is_repeated_candidate": False,
            "llm_latency_ms": 2.0, "llm_prompt_tokens": 3, "llm_completion_tokens": 4,
            "env_step_executed": status == "completed",
        }
        (run_dir / "verifier_contexts.jsonl").write_text(json.dumps(attempt) + "\n", encoding="utf-8")
        (run_dir / "events.jsonl").write_text(json.dumps({"event": "llm_call", "prompt_tokens": 3, "completion_tokens": 4, "latency_ms": 2}) + "\n", encoding="utf-8")
        summary = base_summary(
            status=status, completed_rounds=1, max_rounds=1,
            error=("VerifierExhaustedError: rejected" if status == "verifier_exhausted" else "VerifierRuntimeError: canary" if status == "verifier_error" else None),
        )
        return run_dir, summary


def test_test_split_firewall_default_denial_and_explicit_unlock(tmp_path):
    evaluator = RolloutEvaluator(tmp_path, FakeEpisodeRunner())
    with pytest.raises(TestSplitAccessError):
        evaluator.evaluate_verifier(NoOpVerifier(), "noop", "test", seeds=[CANONICAL_SEED_SPLITS["test"][0]])
    episodes, _, _ = evaluator.evaluate_verifier(
        NoOpVerifier(), "noop", "test", allow_test_split=True, profile="smoke",
        seeds=[CANONICAL_SEED_SPLITS["test"][0]], evaluation_id="explicit_unlock_schema_only",
    )
    assert episodes[0].seed_id == 3000


def test_evaluation_artifacts_attempt_loading_and_batch_continuation(tmp_path):
    runner = FakeEpisodeRunner(["verifier_error", "completed"])
    evaluator = RolloutEvaluator(tmp_path, runner)
    seeds = CANONICAL_SEED_SPLITS["train"][:2]
    episodes, aggregate, root = evaluator.evaluate_verifier(
        NoOpVerifier(), "noop", "train", profile="smoke", seeds=seeds, evaluation_id="artifact_test",
    )
    assert len(episodes) == len(runner.calls) == 2
    assert episodes[0].terminal_reason == "verifier_error" and episodes[0].episode_score == 0
    assert episodes[1].episode_score == pytest.approx(1 / 12)
    assert aggregate.mean_episode_score == pytest.approx(1 / 24)
    assert (root / "config_snapshot.yaml").exists()
    assert (root / "seed_manifest.json").exists()
    assert len((root / "episode_results.jsonl").read_text().splitlines()) == 2
    artifact = json.loads((root / "aggregate.json").read_text())
    for key in ("heuristic", "model_digest", "seed_manifest_hash", "evaluation_config_hash", "source_hashes"):
        assert key in artifact
    attempt = json.loads((root / "rollouts" / "seed_1000" / "verifier_attempts.jsonl").read_text())
    assert (attempt["verifier_id"], attempt["split"], attempt["seed_id"]) == ("noop", "train", 1000)
    assert "context" not in attempt
    assert (root / "rollouts" / "seed_1000" / "contexts" / f"{attempt['full_context_hash']}.json").exists()
