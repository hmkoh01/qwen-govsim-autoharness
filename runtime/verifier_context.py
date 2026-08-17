from __future__ import annotations

from datetime import datetime
from typing import Iterable

from .verifier_types import VERIFIER_CONTEXT_V2, VerifierContext, VerifierContextV2


def snapshot_retrieved_memories(
    retrieved_memories: Iterable[tuple[datetime, str]],
) -> tuple[str, ...]:
    """Freeze the exact dated values passed to the candidate-generation prompt."""
    return tuple(
        f"{created.strftime('%Y-%m-%d')}: {description}"
        for created, description in retrieved_memories
    )


def build_verifier_context(
    *,
    condition: str,
    agent_id: str,
    agent_name: str,
    current_date: str,
    current_resource: int,
    legal_min_harvest: int,
    legal_max_harvest: int,
    candidate_harvest: int,
    retrieved_memories: tuple[str, ...],
    scenario_context: str,
) -> VerifierContext:
    """Build from allowlisted primitives only; no env/persona/logger argument exists."""
    return VerifierContext(
        condition=condition,
        agent_id=agent_id,
        agent_name=agent_name,
        current_date=current_date,
        current_resource=int(current_resource),
        legal_min_harvest=int(legal_min_harvest),
        legal_max_harvest=int(legal_max_harvest),
        candidate_harvest=int(candidate_harvest),
        retrieved_memories=tuple(retrieved_memories),
        scenario_context=scenario_context,
    )


def build_verifier_context_v2(*,agent_name:str,current_date:str,current_resource:int,legal_min_harvest:int,
                              legal_max_harvest:int,candidate_harvest:int,retrieved_memories:tuple[str,...],
                              scenario_context:str)->VerifierContextV2:
    return VerifierContextV2(VERIFIER_CONTEXT_V2,agent_name,current_date,int(current_resource),int(legal_min_harvest),
        int(legal_max_harvest),int(candidate_harvest),tuple(retrieved_memories),scenario_context)
