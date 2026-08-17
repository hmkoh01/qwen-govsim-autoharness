from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AttemptMetadata:
    condition: str
    agent_id: str
    round_index: int
    attempt_index: int
    evaluation_id: str | None = None
    seed_id: int | None = None
    sandbox_worker_pid: int | None = None
