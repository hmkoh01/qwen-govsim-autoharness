from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from GO.runtime import VerifierContext, VerifierContextV2


MAX_CRITIC_EVIDENCE = 5


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True, slots=True)
class AttemptEvidence:
    attempt_index: int
    candidate: int
    accept: bool
    risk_score: float | None
    reason: str | None
    reason_contract_valid: bool | None
    is_repeated_candidate: bool


@dataclass(frozen=True, slots=True)
class PostHocFeedback:
    round_index: int
    resource_before_harvest: int | None
    resource_after_harvest: int | None
    resource_after_reproduction: int | None
    team_final_requested_harvests: tuple[tuple[str, int], ...]
    team_actual_harvests: tuple[tuple[str, int], ...]
    total_requested: int | None
    total_actual: int | None
    round_caused_collapse: bool
    episode_terminal_reason: str
    episode_survival_months: int
    episode_score: float
    resource_history: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["team_final_requested_harvests"] = dict(self.team_final_requested_harvests)
        value["team_actual_harvests"] = dict(self.team_actual_harvests)
        value["resource_history"] = list(self.resource_history)
        return value


@dataclass(frozen=True, slots=True)
class CriticalDecisionEvidence:
    evidence_id: str
    seed_id: int
    round_index: int
    date: str
    agent_id: str
    agent_name: str
    evidence_type: str
    runtime_context: VerifierContext | VerifierContextV2
    attempt_history: tuple[AttemptEvidence, ...]
    accepted_candidate: int | None
    accepted_risk_score: float | None
    accepted_reason: str | None
    posthoc_feedback: PostHocFeedback
    error_category: str | None = None
    sanitized_error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id, "seed_id": self.seed_id,
            "round_index": self.round_index, "date": self.date,
            "agent_id": self.agent_id, "agent_name": self.agent_name,
            "evidence_type": self.evidence_type,
            "runtime_context": self.runtime_context.to_dict(),
            "attempt_history": [asdict(item) for item in self.attempt_history],
            "accepted_candidate": self.accepted_candidate,
            "accepted_risk_score": self.accepted_risk_score,
            "accepted_reason": self.accepted_reason,
            "posthoc_feedback": self.posthoc_feedback.to_dict(),
            "error_category": self.error_category,
            "sanitized_error_message": self.sanitized_error_message,
        }


@dataclass(frozen=True, slots=True)
class CriticEvidenceBundle:
    verifier_id: str
    split: str
    seed_id: int
    terminal_reason: str
    survival_months: int
    episode_score: float
    configured_max_rounds: int
    resource_trajectory: tuple[dict[str, Any], ...]
    evidence_items: tuple[CriticalDecisionEvidence, ...]
    selection_strategy: str
    max_evidence: int = MAX_CRITIC_EVIDENCE
    eligible_for_critic: bool = True

    def __post_init__(self):
        if len(self.evidence_items) > self.max_evidence or self.max_evidence != MAX_CRITIC_EVIDENCE:
            raise ValueError("critic evidence limit violated")

    def to_dict(self) -> dict[str, Any]:
        return {
            "verifier_id": self.verifier_id, "split": self.split, "seed_id": self.seed_id,
            "terminal_reason": self.terminal_reason, "survival_months": self.survival_months,
            "episode_score": self.episode_score, "configured_max_rounds": self.configured_max_rounds,
            "resource_trajectory": list(self.resource_trajectory),
            "evidence_items": [item.to_dict() for item in self.evidence_items],
            "selection_strategy": self.selection_strategy, "max_evidence": self.max_evidence,
            "eligible_for_critic": self.eligible_for_critic,
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    def sha256(self) -> str:
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()
