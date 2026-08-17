from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .context_store import ContextStore, EvidenceIntegrityError
from .evidence_schemas import (
    MAX_CRITIC_EVIDENCE, AttemptEvidence, CriticalDecisionEvidence,
    CriticEvidenceBundle, PostHocFeedback, canonical_json,
)


CANONICAL_AGENT_ORDER = ("persona_0", "persona_1", "persona_2", "persona_3", "persona_4")
_ELIGIBLE_FAILURES = frozenset({
    "resource_collapse", "verifier_exhausted", "verifier_error", "verifier_timeout",
    "verifier_contract_violation", "generated_verifier_execution_failure",
})


class CriticEvidenceSplitError(PermissionError):
    __test__ = False


def is_critic_eligible_episode(terminal_reason: str, survival_months: int, configured_max_rounds: int, profile: str = "full") -> bool:
    if profile == "smoke" or configured_max_rounds < 12:
        return False
    if terminal_reason == "runner_error":
        return False
    if terminal_reason == "max_rounds":
        return False
    return terminal_reason in _ELIGIBLE_FAILURES


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _round_map(mapping: dict, round_index: int) -> dict[str, int]:
    value = mapping.get(str(round_index), mapping.get(round_index, {}))
    return {str(key): int(number) for key, number in (value or {}).items()}


def _resource_value(trajectory: list[dict], round_index: int, stage: str) -> int | None:
    values = [row.get("resource") for row in trajectory if int(row.get("round", -1)) == round_index and row.get("stage") == stage]
    return int(values[-1]) if values and values[-1] is not None else None


def _resource_before(trajectory: list[dict], round_index: int) -> int | None:
    if round_index == 0:
        initial = next((row.get("resource") for row in trajectory if row.get("stage") == "initial"), None)
        return int(initial) if initial is not None else None
    return _resource_value(trajectory, round_index - 1, "after_reproduction")


def _posthoc(episode: dict, summary: dict, round_index: int) -> PostHocFeedback:
    trajectory = list(episode.get("resource_trajectory") or summary.get("resource_trajectory") or [])
    requested = _round_map(summary.get("requested_harvest") or {}, round_index)
    actual = _round_map(summary.get("actual_harvest") or {}, round_index)
    terminal_round = max(0, int(episode["survival_months"]) - 1)
    return PostHocFeedback(
        round_index=round_index,
        resource_before_harvest=_resource_before(trajectory, round_index),
        resource_after_harvest=_resource_value(trajectory, round_index, "after_harvest"),
        resource_after_reproduction=_resource_value(trajectory, round_index, "after_reproduction"),
        team_final_requested_harvests=tuple((agent, requested[agent]) for agent in CANONICAL_AGENT_ORDER if agent in requested),
        team_actual_harvests=tuple((agent, actual[agent]) for agent in CANONICAL_AGENT_ORDER if agent in actual),
        total_requested=sum(requested.values()) if requested else None,
        total_actual=sum(actual.values()) if actual else None,
        round_caused_collapse=episode["terminal_reason"] == "resource_collapse" and round_index == terminal_round,
        episode_terminal_reason=episode["terminal_reason"],
        episode_survival_months=int(episode["survival_months"]), episode_score=float(episode["episode_score"]),
        resource_history=tuple(trajectory),
    )


def _attempt(row: dict) -> AttemptEvidence:
    required = {"attempt_index", "candidate", "accept", "is_repeated_candidate"}
    if not required <= set(row):
        raise EvidenceIntegrityError(f"malformed attempt record; missing={sorted(required - set(row))}")
    return AttemptEvidence(
        int(row["attempt_index"]), int(row["candidate"]), bool(row["accept"]),
        None if row.get("risk_score") is None else float(row["risk_score"]),
        None if row.get("reason") is None else str(row["reason"]),
        None if row.get("reason_contract_valid") is None else bool(row["reason_contract_valid"]),
        bool(row["is_repeated_candidate"]),
    )


def _sanitize_error(value: str | None) -> str | None:
    if not value:
        return None
    first_line = str(value).splitlines()[0]
    first_line = re.sub(r"(?:[A-Za-z]:\\|/)[^\s:]+", "<path>", first_line)
    return first_line[:500]


def _evidence_id(verifier_id: str, seed_id: int, round_index: int, agent_id: str, context_hash: str, history: tuple[AttemptEvidence, ...]) -> str:
    payload = {
        "verifier_id": verifier_id, "seed_id": seed_id, "round_index": round_index,
        "agent_id": agent_id, "full_context_hash": context_hash,
        "attempt_history": [asdict(item) for item in history],
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


class CriticEvidenceBuilder:
    def build(self, evaluation_dir: Path, seed_id: int, *, split: str = "train", write_artifact: bool = True) -> CriticEvidenceBundle:
        if split != "train":
            raise CriticEvidenceSplitError("Critic evidence may only be built from the train split")
        root = Path(evaluation_dir)
        episodes = _read_jsonl(root / "episode_results.jsonl")
        matching = [row for row in episodes if int(row["seed_id"]) == int(seed_id)]
        if len(matching) != 1:
            raise EvidenceIntegrityError(f"expected exactly one episode for seed {seed_id}")
        episode = matching[0]
        if episode.get("split") != "train":
            raise CriticEvidenceSplitError("artifact split is not train")
        aggregate = json.loads((root / "aggregate.json").read_text(encoding="utf-8"))
        profile = str(aggregate.get("profile", "full"))
        configured_max_rounds = int(aggregate.get("max_rounds", 12))
        eligible = is_critic_eligible_episode(
            str(episode["terminal_reason"]), int(episode["survival_months"]), configured_max_rounds, profile,
        )
        rollout = root / "rollouts" / f"seed_{seed_id}"
        attempts = _read_jsonl(rollout / "verifier_attempts.jsonl")
        summary = json.loads((rollout / "run_summary.json").read_text(encoding="utf-8"))
        items: list[CriticalDecisionEvidence] = []
        strategy = "ineligible_episode"
        if eligible:
            reason = str(episode["terminal_reason"])
            if reason == "resource_collapse":
                strategy = "terminal_round_canonical_agent_order"
                terminal_round = max(0, int(episode["survival_months"]) - 1)
                for agent in CANONICAL_AGENT_ORDER:
                    rows = [row for row in attempts if int(row.get("round", -1)) == terminal_round and row.get("agent") == agent]
                    if rows:
                        items.append(self._make_item(episode, summary, rows, rollout, "resource_collapse"))
            elif reason == "verifier_exhausted":
                strategy = "failing_turn_then_recent_accepts"
                detail = episode.get("failure_detail") or summary.get("verifier_failure_detail") or {}
                failure_agent = detail.get("agent")
                failure_round = int(detail.get("round", 0))
                failure_rows = [row for row in attempts if row.get("agent") == failure_agent and int(row.get("round", -1)) == failure_round]
                if not failure_rows:
                    raise EvidenceIntegrityError("exhaustion attempt history missing")
                items.append(self._make_item(episode, summary, failure_rows, rollout, "verifier_exhausted"))
                accepted = [row for row in attempts if row.get("accept") and not (row.get("agent") == failure_agent and int(row.get("round", -1)) == failure_round)]
                for row in sorted(accepted, key=lambda x: (int(x.get("round", -1)), CANONICAL_AGENT_ORDER.index(x["agent"])), reverse=True)[:4]:
                    group = [x for x in attempts if x.get("agent") == row["agent"] and int(x.get("round", -1)) == int(row["round"])]
                    items.append(self._make_item(episode, summary, group, rollout, "prior_accepted_decision"))
            else:
                strategy = "verifier_failure_invocation"
                detail = episode.get("failure_detail") or summary.get("verifier_failure_detail") or {}
                rows = [row for row in attempts if row.get("agent") == detail.get("agent") and int(row.get("round", -1)) == int(detail.get("round", -1))]
                items.append(self._make_failure_item(episode, summary, rows, rollout, reason, detail))
        bundle = CriticEvidenceBundle(
            str(episode["verifier_id"]), "train", int(seed_id), str(episode["terminal_reason"]),
            int(episode["survival_months"]), float(episode["episode_score"]), configured_max_rounds,
            tuple(episode.get("resource_trajectory") or ()), tuple(items[:MAX_CRITIC_EVIDENCE]),
            strategy, eligible_for_critic=eligible,
        )
        if write_artifact:
            target = root / "critic_evidence"
            target.mkdir(exist_ok=True)
            path = target / f"bundle_{bundle.sha256()}.json"
            canonical = bundle.to_json()
            if path.exists() and path.read_text(encoding="utf-8") != canonical:
                raise EvidenceIntegrityError("bundle hash collision/integrity failure")
            if not path.exists():
                path.write_text(canonical, encoding="utf-8")
        return bundle

    def _make_item(self, episode, summary, rows, rollout, evidence_type):
        rows = sorted(rows, key=lambda row: int(row["attempt_index"]))
        store = ContextStore(rollout / "contexts")
        resolved = []
        for row in rows:
            attempt_context = store.get(str(row["full_context_hash"]))
            if attempt_context.candidate_harvest != int(row["candidate"]):
                raise EvidenceIntegrityError("attempt candidate does not match stored context")
            resolved.append(attempt_context)
        final = rows[-1]
        context = resolved[-1]
        history = tuple(_attempt(row) for row in rows)
        accepted = next((row for row in reversed(rows) if row.get("accept")), None)
        evidence_id = _evidence_id(str(episode["verifier_id"]), int(episode["seed_id"]), int(final["round"]), str(final["agent"]), context.sha256(), history)
        return CriticalDecisionEvidence(
            evidence_id, int(episode["seed_id"]), int(final["round"]), str(final["date"]),
            str(final["agent"]), context.agent_name, evidence_type, context, history,
            None if accepted is None else int(accepted["candidate"]),
            None if accepted is None else float(accepted["risk_score"]),
            None if accepted is None else str(accepted["reason"]),
            _posthoc(episode, summary, int(final["round"])),
        )

    def _make_failure_item(self, episode, summary, rows, rollout, evidence_type, detail):
        if rows:
            item = self._make_item(episode, summary, rows, rollout, evidence_type)
            return CriticalDecisionEvidence(**{
                **{field: getattr(item, field) for field in item.__dataclass_fields__},
                "error_category": detail.get("error_type") or evidence_type,
                "sanitized_error_message": _sanitize_error(detail.get("message")),
            })
        context_hash = detail.get("full_context_hash")
        if not context_hash:
            raise EvidenceIntegrityError("failure context reference missing")
        context = ContextStore(rollout / "contexts").get(str(context_hash))
        candidate = int(detail.get("candidate", context.candidate_harvest))
        if candidate != context.candidate_harvest:
            raise EvidenceIntegrityError("failure candidate does not match stored context")
        history = (AttemptEvidence(int(detail.get("attempt_index", 0)), candidate, False, None, None, None, False),)
        round_index = int(detail.get("round", 0))
        agent_id = str(detail.get("agent") or "")
        if not agent_id: raise EvidenceIntegrityError("failure logging metadata missing agent ID")
        return CriticalDecisionEvidence(
            _evidence_id(str(episode["verifier_id"]), int(episode["seed_id"]), round_index, agent_id, context.sha256(), history),
            int(episode["seed_id"]), round_index, str(detail.get("date") or context.current_date),
            agent_id, context.agent_name, evidence_type, context, history, None, None, None,
            _posthoc(episode, summary, round_index), detail.get("error_type") or evidence_type,
            _sanitize_error(detail.get("message")),
        )
