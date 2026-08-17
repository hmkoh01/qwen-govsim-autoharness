from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class SandboxStatus(str, Enum):
    OK = "OK"
    STARTUP_ERROR = "STARTUP_ERROR"
    SOURCE_INTEGRITY_ERROR = "SOURCE_INTEGRITY_ERROR"
    STATIC_VALIDATION_ERROR = "STATIC_VALIDATION_ERROR"
    COMPILE_ERROR = "COMPILE_ERROR"
    LOAD_ERROR = "LOAD_ERROR"
    TIMEOUT = "TIMEOUT"
    MEMORY_LIMIT = "MEMORY_LIMIT"
    CPU_LIMIT = "CPU_LIMIT"
    RUNTIME_EXCEPTION = "RUNTIME_EXCEPTION"
    OUTPUT_CONTRACT_ERROR = "OUTPUT_CONTRACT_ERROR"
    PRESCRIPTIVE_REASON = "PRESCRIPTIVE_REASON"
    PROTOCOL_ERROR = "PROTOCOL_ERROR"
    WORKER_DIED = "WORKER_DIED"
    OTHER = "OTHER"


@dataclass(frozen=True, slots=True)
class SandboxExecutionResult:
    verifier_id: str
    request_id: str
    status: str
    decision: dict[str, Any] | None = None
    error_code: str | None = None
    sanitized_error: str | None = None
    wall_time_ms: float | None = None
    worker_cpu_time_ms: float | None = None
    worker_rss_mb: float | None = None
    worker_pid: int | None = None
    source_hash_verified: bool = False
    input_hash_before: str | None = None
    input_hash_after: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluator_terminal_reason(status: str) -> str | None:
    if status == SandboxStatus.TIMEOUT.value:
        return "verifier_timeout"
    if status in {SandboxStatus.OUTPUT_CONTRACT_ERROR.value, SandboxStatus.PRESCRIPTIVE_REASON.value}:
        return "verifier_contract_violation"
    if status in {
        SandboxStatus.MEMORY_LIMIT.value, SandboxStatus.CPU_LIMIT.value,
        SandboxStatus.RUNTIME_EXCEPTION.value, SandboxStatus.COMPILE_ERROR.value,
        SandboxStatus.LOAD_ERROR.value, SandboxStatus.WORKER_DIED.value,
    }:
        return "generated_verifier_execution_failure"
    return None
