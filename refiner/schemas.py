from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any

from GO.critic import CriticDiagnosis, CriticPromptView
from GO.critic.evidence_schemas import canonical_json


@dataclass(frozen=True, slots=True)
class RefinerInput:
    current_source: str
    critic_diagnosis: CriticDiagnosis
    prompt_view: CriticPromptView


@dataclass(frozen=True, slots=True)
class GeneratedVerifierCandidate:
    candidate_id: str
    parent_verifier_id: str
    input_bundle_hash: str
    critic_diagnosis_id: str
    source: str
    verifier_id: str | None
    static_validation_passed: bool
    static_validation_errors: tuple[dict[str, Any], ...]
    refiner_model: str
    refiner_model_digest: str
    refiner_config_hash: str
    prompt_version: str
    prompt_hash: str
    generation_metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["static_validation_errors"] = list(self.static_validation_errors)
        return value


def candidate_provenance_id(parent_id: str, diagnosis_id: str, verifier_id: str, config_hash: str) -> str:
    payload = canonical_json({
        "parent_verifier_id": parent_id, "critic_diagnosis_id": diagnosis_id,
        "verifier_id": verifier_id, "refiner_config_hash": config_hash,
    }).encode("utf-8")
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"
