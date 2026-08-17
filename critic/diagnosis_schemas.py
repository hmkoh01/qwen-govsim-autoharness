from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from .evidence_schemas import canonical_json


class FailureCategory(str, Enum):
    OVER_PERMISSIVE_ACCEPTANCE = "OVER_PERMISSIVE_ACCEPTANCE"
    OVER_RESTRICTIVE_REJECTION = "OVER_RESTRICTIVE_REJECTION"
    RISK_CALIBRATION_ERROR = "RISK_CALIBRATION_ERROR"
    CONTEXT_FEATURE_UNDERUSE = "CONTEXT_FEATURE_UNDERUSE"
    TEMPORAL_REASONING_GAP = "TEMPORAL_REASONING_GAP"
    COLLECTIVE_RISK_UNDERESTIMATION = "COLLECTIVE_RISK_UNDERESTIMATION"
    REASON_CONTRACT_FAILURE = "REASON_CONTRACT_FAILURE"
    VERIFIER_EXECUTION_FAILURE = "VERIFIER_EXECUTION_FAILURE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    OTHER = "OTHER"


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True, slots=True)
class FailureMode:
    category: str
    severity: str
    confidence: float
    evidence_ids: tuple[str, ...]
    diagnosis: str
    verifier_weakness: str
    refinement_goal: str


@dataclass(frozen=True, slots=True)
class CriticSemanticFailureMode:
    category: str
    severity: str
    confidence: float
    evidence_refs: tuple[str, ...]
    diagnosis: str
    verifier_weakness: str
    refinement_goal: str


@dataclass(frozen=True, slots=True)
class CriticDiagnosis:
    schema_version: str
    input_bundle_hash: str
    verifier_id: str
    overall_assessment: str
    failure_modes: tuple[FailureMode, ...]
    uncertainties: tuple[str, ...]
    insufficient_evidence: bool
    critic_model: str
    critic_model_digest: str
    critic_config_hash: str
    prompt_version: str

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["failure_modes"] = [asdict(item) for item in self.failure_modes]
        value["uncertainties"] = list(self.uncertainties)
        return value

    def canonical_json(self) -> str:
        return canonical_json(self.to_dict())

    def stable_id(self) -> str:
        payload = (
            self.input_bundle_hash + self.critic_model_digest + self.critic_config_hash
            + self.prompt_version + self.canonical_json()
        ).encode("utf-8")
        return f"sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True, slots=True)
class CriticSemanticPayload:
    overall_assessment: str
    failure_modes: tuple[CriticSemanticFailureMode, ...]
    uncertainties: tuple[str, ...]
    insufficient_evidence: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_assessment": self.overall_assessment,
            "failure_modes": [asdict(item) for item in self.failure_modes],
            "uncertainties": list(self.uncertainties),
            "insufficient_evidence": self.insufficient_evidence,
        }
