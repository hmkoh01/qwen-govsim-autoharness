from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class VerifierContext:
    """Legacy V1 context retained only for immutable artifact replay."""

    condition: str
    agent_id: str
    agent_name: str
    current_date: str
    current_resource: int
    legal_min_harvest: int
    legal_max_harvest: int
    candidate_harvest: int
    retrieved_memories: tuple[str, ...]
    scenario_context: str

    def __post_init__(self) -> None:
        if not self.condition or not self.agent_id or not self.agent_name:
            raise ValueError("condition and agent identity must be non-empty")
        if self.legal_min_harvest > self.legal_max_harvest:
            raise ValueError("invalid legal harvest range")
        if not isinstance(self.retrieved_memories, tuple):
            raise TypeError("retrieved_memories must be an immutable tuple")

    def to_dict(self) -> dict:
        value = asdict(self)
        value["retrieved_memories"] = list(self.retrieved_memories)
        return value

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )

    def sha256(self) -> str:
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()

    def base_state_sha256(self) -> str:
        value = self.to_dict()
        del value["candidate_harvest"]
        encoded = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


VERIFIER_CONTEXT_V2 = "verifier-context-v2"


@dataclass(frozen=True, slots=True)
class VerifierContextV2:
    """Prompt-parity runtime input: rendered harvest information plus candidate."""

    schema_version: str
    agent_name: str
    current_date: str
    current_resource: int
    legal_min_harvest: int
    legal_max_harvest: int
    candidate_harvest: int
    retrieved_memories: tuple[str, ...]
    scenario_context: str

    def __post_init__(self) -> None:
        if self.schema_version != VERIFIER_CONTEXT_V2: raise ValueError("unsupported runtime context schema")
        if not self.agent_name or not self.current_date or not self.scenario_context: raise ValueError("prompt-visible identity/date/scenario must be non-empty")
        if self.legal_min_harvest > self.legal_max_harvest: raise ValueError("invalid legal harvest range")
        if self.current_resource != self.legal_max_harvest: raise ValueError("resource/range parity invariant failed")
        if not isinstance(self.retrieved_memories, tuple): raise TypeError("retrieved_memories must be an immutable tuple")

    def to_dict(self) -> dict:
        value=asdict(self);value["retrieved_memories"]=list(self.retrieved_memories);return value
    def to_json(self) -> str:
        return json.dumps(self.to_dict(),ensure_ascii=False,sort_keys=True,separators=(",",":"))
    def sha256(self) -> str:return hashlib.sha256(self.to_json().encode()).hexdigest()
    def base_state_sha256(self) -> str:
        value=self.to_dict();del value["candidate_harvest"]
        return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class VerifierDecision:
    """A judgment only; reason must explain risk and must not prescribe an action."""

    accept: bool
    risk_score: float
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.accept, bool):
            raise TypeError("accept must be bool")
        if not isinstance(self.risk_score, (int, float)) or not math.isfinite(
            float(self.risk_score)
        ):
            raise TypeError("risk_score must be a finite number")
        if not 0.0 <= float(self.risk_score) <= 1.0:
            raise ValueError("risk_score must be between 0.0 and 1.0")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
