from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class EvaluationStatus(str, Enum):
    PENDING_EVALUATION = "PENDING_EVALUATION"
    EVALUATED = "EVALUATED"
    EVALUATION_ERROR = "EVALUATION_ERROR"


class SearchStopReason(str, Enum):
    HEURISTIC_ONE = "HEURISTIC_ONE"


@dataclass(slots=True)
class HypothesisNode:
    node_id: str
    verifier_id: str
    parent_node_id: str | None
    depth: int
    source_artifact_ref: str
    created_by_mutation_id: str | None
    evaluation_status: str = EvaluationStatus.PENDING_EVALUATION.value
    train_evaluation_id: str | None = None
    train_heuristic: float | None = None
    train_num_episodes: int | None = None
    train_survival_rate: float | None = None
    train_mean_survival_months: float | None = None
    train_verifier_failure_rate: float | None = None
    pull_count: int = 0
    child_node_ids: list[str] = field(default_factory=list)
    selected_for_refinement_count: int = 0
    created_sequence: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class TrainEvaluationRecord:
    sequence: int
    node_id: str
    evaluation_id: str
    heuristic: float | None
    num_episodes: int | None
    survival_rate: float | None
    mean_survival_months: float | None
    verifier_failure_rate: float | None
    status: str


@dataclass(frozen=True, slots=True)
class MutationAttemptRecord:
    sequence: int
    mutation_id: str
    parent_node_id: str
    status: str
    failure_stage: str | None
    failure_code: str | None
    child_verifier_id: str | None
    admitted: bool
    mutation_is_noop: bool
    created_new_node: bool
    duplicate_existing_node: bool
    artifact_path: str


@dataclass(frozen=True, slots=True)
class NodeSample:
    node_id: str
    heuristic: float
    pull_count: int
    alpha: float
    beta: float
    sampled_theta: float


@dataclass(frozen=True, slots=True)
class SelectionDecision:
    selection_index: int
    tree_state_hash: str
    eligible_node_ids: tuple[str, ...]
    per_node: tuple[NodeSample, ...]
    selected_node_id: str
    selector_config_hash: str
    rng_state_before_hash: str
    rng_state_after_hash: str
    status: str = "PENDING_MUTATION"

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["eligible_node_ids"] = list(self.eligible_node_ids)
        value["per_node"] = [asdict(item) for item in self.per_node]
        return value
