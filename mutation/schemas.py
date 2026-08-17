from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any


class MutationStatus(str, Enum):
    SUCCESS = "SUCCESS"
    INELIGIBLE_EVIDENCE = "INELIGIBLE_EVIDENCE"
    PROVENANCE_ERROR = "PROVENANCE_ERROR"
    CRITIC_FAILED = "CRITIC_FAILED"
    REFINER_FAILED = "REFINER_FAILED"
    STATIC_VALIDATION_FAILED = "STATIC_VALIDATION_FAILED"
    SANDBOX_VALIDATION_FAILED = "SANDBOX_VALIDATION_FAILED"
    PIPELINE_ERROR = "PIPELINE_ERROR"


@dataclass(frozen=True, slots=True)
class VerifierArtifact:
    verifier_id: str
    source: str
    source_path: str
    parent_verifier_id: str | None
    static_validation_status: str
    sandbox_validation_status: str
    provenance: dict[str, Any]


@dataclass(frozen=True, slots=True)
class EvaluationArtifactRef:
    evaluation_id: str
    path: str
    split: str
    eligible_for_critic: bool
    terminal_reason: str
    configured_max_rounds: int
    synthetic_fixture: bool = False
    evidence_bundle_path: str | None = None


@dataclass(frozen=True, slots=True)
class MutationResult:
    mutation_id: str
    status: str
    failure_stage: str | None
    failure_code: str | None
    sanitized_error: str | None
    parent_verifier_id: str
    child_verifier_id: str | None
    mutation_is_noop: bool
    input_evaluation_id: str
    seed_id: int
    evidence_bundle_hash: str | None
    critic_diagnosis_id: str | None
    critic_prompt_hash: str | None
    refiner_prompt_hash: str | None
    static_validation_passed: bool | None
    sandbox_validation_passed: bool | None
    admitted: bool
    critic_calls: int
    refiner_calls: int
    sandbox_worker_starts: int
    runtime_seconds: float
    artifact_path: str
    selected: bool = False
    final: bool = False
    sandbox_validation_profile: str | None = None

    def to_dict(self): return asdict(self)
