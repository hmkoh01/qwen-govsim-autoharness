from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .evidence_schemas import CriticEvidenceBundle, canonical_json


PROMPT_VIEW_SCHEMA_VERSION = "1.1"


@dataclass(frozen=True, slots=True)
class CriticPromptView:
    schema_version: str
    input_bundle_hash: str
    verifier_id: str
    split: str
    seed_id: int
    episode: dict[str, Any]
    collective_failure_context: dict[str, Any]
    evidence: tuple[dict[str, Any], ...]
    evidence_reference_map: tuple[tuple[str, str], ...]

    @classmethod
    def from_bundle(cls, bundle: CriticEvidenceBundle) -> "CriticPromptView":
        collective = (
            bundle.evidence_items[0].posthoc_feedback.to_dict()
            if bundle.evidence_items else {}
        )
        evidence = []
        reference_map = []
        for index, item in enumerate(bundle.evidence_items, 1):
            ref = f"E{index}"
            reference_map.append((ref, item.evidence_id))
            evidence.append({
                "evidence_ref": ref,
                "evidence_type": item.evidence_type,
                "round_index": item.round_index, "date": item.date,
                "agent": {"agent_id": item.agent_id, "agent_name": item.agent_name},
                "runtime_context": item.runtime_context.to_dict(),
                "attempts": [
                    {
                        "attempt_index": attempt.attempt_index,
                        "candidate": attempt.candidate, "accept": attempt.accept,
                        "risk_score": attempt.risk_score, "reason": attempt.reason,
                        "reason_contract_valid": attempt.reason_contract_valid,
                        "is_repeated_candidate": attempt.is_repeated_candidate,
                    }
                    for attempt in item.attempt_history
                ],
                "accepted_candidate": item.accepted_candidate,
                "accepted_risk_score": item.accepted_risk_score,
                "accepted_reason": item.accepted_reason,
                "error_category": item.error_category,
                "sanitized_error_message": item.sanitized_error_message,
            })
        return cls(
            PROMPT_VIEW_SCHEMA_VERSION, bundle.sha256(), bundle.verifier_id, bundle.split, bundle.seed_id,
            {
                "terminal_reason": bundle.terminal_reason,
                "survival_months": bundle.survival_months,
                "episode_score": bundle.episode_score,
                "configured_max_rounds": bundle.configured_max_rounds,
                "resource_trajectory": list(bundle.resource_trajectory),
            },
            collective,
            tuple(evidence),
            tuple(reference_map),
        )

    @property
    def allowed_evidence_refs(self) -> tuple[str, ...]:
        return tuple(ref for ref, _ in self.evidence_reference_map)

    def reference_map_dict(self) -> dict[str, str]:
        return dict(self.evidence_reference_map)

    def reference_map_json(self) -> str:
        return canonical_json(self.reference_map_dict())

    def reference_map_hash(self) -> str:
        return hashlib.sha256(self.reference_map_json().encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "input_bundle_hash": self.input_bundle_hash,
            "verifier_id": self.verifier_id, "split": self.split, "seed_id": self.seed_id,
            "episode": self.episode,
            "collective_failure_context": self.collective_failure_context,
            "evidence": list(self.evidence),
        }

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    def sha256(self) -> str:
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()
