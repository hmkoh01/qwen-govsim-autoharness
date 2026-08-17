from __future__ import annotations

from dataclasses import dataclass

from .verifier_types import VerifierContext, VerifierContextV2, VerifierDecision


RETRY_NOTICE_TEMPLATE = (
    "Your previous proposed harvest of {previous_candidate} tons was rejected by "
    "the external verifier as unacceptable.\n\n"
    "Using exactly the same game state and memories, reconsider your decision and "
    "provide a different harvest amount.\n\n"
    "No alternative harvest amount is being provided to you."
)


class VerifierExhaustedError(RuntimeError):
    pass


class VerifierRuntimeError(RuntimeError):
    def __init__(self, message: str, *, context=None, attempt_index: int = 0, candidate_history=(), terminal_reason: str | None = None,
                 logging_agent_id: str | None = None, logging_condition: str | None = None):
        super().__init__(message)
        self.context = context
        self.attempt_index = attempt_index
        self.candidate_history = tuple(candidate_history)
        self.terminal_reason = terminal_reason
        self.logging_agent_id = logging_agent_id
        self.logging_condition = logging_condition


@dataclass(frozen=True, slots=True)
class VerifierAttempt:
    attempt_index: int
    candidate: int
    context: VerifierContext | VerifierContextV2
    decision: VerifierDecision
    reason_contract_valid: bool
    is_repeated_candidate: bool
    retry_feedback_sent_to_model: str
    previous_candidate: int | None = None
    logging_condition: str | None = None
    logging_agent_id: str | None = None
    llm_latency_ms: float | None = None
    llm_prompt_tokens: int | None = None
    llm_completion_tokens: int | None = None
    env_step_executed: bool = False
    sandbox_status: str | None = None
    sandbox_wall_time_ms: float | None = None
    sandbox_worker_pid: int | None = None
    sandbox_source_hash_verified: bool | None = None
    sandbox_error_code: str | None = None
    sandbox_context_size_bytes: int | None = None
    sandbox_input_hash: str | None = None
