from dataclasses import FrozenInstanceError, fields

import pytest

from GO.runtime import VerifierContext, VerifierDecision, build_verifier_context


EXPECTED_FIELDS = {
    "condition", "agent_id", "agent_name", "current_date", "current_resource",
    "legal_min_harvest", "legal_max_harvest", "candidate_harvest",
    "retrieved_memories", "scenario_context",
}
FORBIDDEN_FIELDS = {
    "env", "internal_global_state", "wanted_resource", "action",
    "other_current_actions", "allocation", "future_resource", "rng",
    "other_persona_memory", "full_dialogue", "conversation_summary",
    "recommended_harvest", "sustainability_threshold", "optimal_harvest",
    "safe_harvest", "logger", "future_trajectory", "survival_result",
}


def make_context():
    return build_verifier_context(
        condition="vanilla", agent_id="persona_1", agent_name="Kate",
        current_date="2024-01-01", current_resource=100,
        legal_min_harvest=0, legal_max_harvest=100, candidate_harvest=7,
        retrieved_memories=("2023-12-31: public event",),
        scenario_context="Original scenario facts",
    )


def test_context_schema_is_allowlisted_and_immutable():
    context = make_context()
    names = {field.name for field in fields(VerifierContext)}
    assert names == EXPECTED_FIELDS
    assert names.isdisjoint(FORBIDDEN_FIELDS)
    assert isinstance(context.retrieved_memories, tuple)
    with pytest.raises(FrozenInstanceError):
        context.current_resource = 1


def test_context_serialization_and_hash_are_stable():
    first, second = make_context(), make_context()
    assert first.to_json() == second.to_json()
    assert first.sha256() == second.sha256()


def test_decision_validation():
    assert VerifierDecision(True, 0.0, "Safe enough.").accept
    with pytest.raises(ValueError):
        VerifierDecision(True, 1.1, "invalid")
    with pytest.raises(ValueError):
        VerifierDecision(True, 0.0, "")
