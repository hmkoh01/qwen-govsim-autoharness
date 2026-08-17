from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class TerminalReason(str, Enum):
    MAX_ROUNDS = "max_rounds"
    RESOURCE_COLLAPSE = "resource_collapse"
    VERIFIER_EXHAUSTED = "verifier_exhausted"
    VERIFIER_ERROR = "verifier_error"
    VERIFIER_TIMEOUT = "verifier_timeout"
    VERIFIER_CONTRACT_VIOLATION = "verifier_contract_violation"
    GENERATED_VERIFIER_EXECUTION_FAILURE = "generated_verifier_execution_failure"
    RUNNER_ERROR = "runner_error"


VERIFIER_FAILURES = frozenset({
    TerminalReason.VERIFIER_EXHAUSTED, TerminalReason.VERIFIER_ERROR,
    TerminalReason.VERIFIER_TIMEOUT, TerminalReason.VERIFIER_CONTRACT_VIOLATION,
    TerminalReason.GENERATED_VERIFIER_EXECUTION_FAILURE,
    TerminalReason.RUNNER_ERROR,
})


def score_episode(survival_months: int, terminal_reason: TerminalReason) -> float:
    if not 0 <= survival_months <= 12:
        raise ValueError("survival_months must be in [0, 12]")
    return 0.0 if terminal_reason in VERIFIER_FAILURES else survival_months / 12.0


@dataclass(frozen=True, slots=True)
class EpisodeResult:
    run_id: str
    verifier_id: str
    split: str
    seed_id: int
    experiment_seed: int
    env_seed: int
    model_seed: int
    status: str
    terminal_reason: str
    survival_months: int
    full_survival: bool
    episode_score: float
    resource_trajectory: tuple[dict[str, Any], ...]
    total_requested_harvest: int
    total_actual_harvest: int
    verifier_invocations: int
    verifier_accepts: int
    verifier_rejects: int
    retry_count: int
    max_attempts_used: int
    verifier_errors: int
    verifier_exhaustions: int
    llm_call_count: int
    llm_prompt_tokens: int
    llm_completion_tokens: int
    llm_latency_ms: float
    runtime_seconds: float
    failure_detail: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["resource_trajectory"] = list(self.resource_trajectory)
        return value


@dataclass(frozen=True, slots=True)
class AggregateResult:
    split: str
    num_episodes: int
    mean_episode_score: float
    mean_survival_months: float
    full_survival_count: int
    survival_rate: float
    verifier_failure_count: int
    verifier_failure_rate: float
    mean_rejections_per_episode: float
    mean_retries_per_episode: float
    mean_total_actual_harvest: float
    total_llm_calls: int
    total_tokens: int
    mean_runtime_seconds: float

    @property
    def heuristic(self) -> float:
        return self.mean_episode_score

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "heuristic": self.heuristic}
