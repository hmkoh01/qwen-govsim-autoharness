from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

import GO.runtime.verifier_persona as persona_module
from GO.runtime import (
    VerifierEnabledFishingPersona,
    VerifierExhaustedError,
    VerifierRuntimeError,
    is_non_prescriptive_reason,
)
from GO.tests.helpers.verifiers import AlwaysRejectVerifier, RejectFirstAttemptVerifier
from simulation.persona.common import PersonaActionHarvesting


class FakeAct:
    def __init__(self, candidates):
        self.candidates = iter(candidates)
        self.contexts = []
        self.model = self

    def choose_how_many_fish_to_chat(self, memories, location, date, context, interval, threshold):
        self.contexts.append(context)
        return next(self.candidates), ["html"]


class FakeMemory:
    def __init__(self):
        self.id_to_node = {"existing": SimpleNamespace(description="existing")}
        self.event_id_to_node = {}
        self.thought_id_to_node = {}
        self.chat_id_to_node = {}
        self.action_id_to_node = {}
        self.save_count = 0

    def save(self):
        self.save_count += 1


def memory_hash(memory):
    payload = sorted((key, node.description) for key, node in memory.id_to_node.items())
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def make_persona(verifier, candidates, attempts):
    persona = VerifierEnabledFishingPersona.__new__(VerifierEnabledFishingPersona)
    persona.agent_id = "persona_1"
    persona.identity = SimpleNamespace(name="Kate")
    persona.verifier_condition = "vanilla"
    persona.action_verifier = verifier
    persona.max_retries = 3
    persona.decision_sink = attempts.append
    persona.act = FakeAct(candidates)
    persona.memory = FakeMemory()
    persona.perceive = SimpleNamespace(perceive=lambda obs: None)
    persona.retrieve = SimpleNamespace(
        retrieve=lambda locations, count: [(datetime(2024, 1, 1), "same memory")]
    )
    return persona


def make_obs():
    return SimpleNamespace(
        current_location="lake", phase="lake", current_time=datetime(2024, 1, 2),
        current_resource_num=100, context="ORIGINAL_GAME_CONTEXT",
        before_harvesting_sustainability_threshold=20,
    )


@pytest.fixture(autouse=True)
def stable_identity_prompt(monkeypatch):
    monkeypatch.setattr(persona_module, "get_sytem_prompt", lambda identity: "IDENTITY_CONTEXT")
    monkeypatch.setattr(
        persona_module,
        "prompt_retry_harvest",
        lambda model, identity, memories, location, date, interval, notice:
            (next(model.candidates), ["html"]),
    )


def test_reject_once_freezes_base_state_memory_and_stages_only_accepted_action():
    attempts = []
    persona = make_persona(RejectFirstAttemptVerifier(), [20, 10], attempts)
    before_count = len(persona.memory.id_to_node)
    before_hash = memory_hash(persona.memory)
    staging = {"persona_0": 7}

    action = persona.loop(make_obs())
    assert staging == {"persona_0": 7}
    assert len(persona.memory.id_to_node) == before_count
    assert memory_hash(persona.memory) == before_hash
    assert [x.candidate for x in attempts] == [20, 10]
    assert [x.decision.accept for x in attempts] == [False, True]
    assert len({x.context.base_state_sha256() for x in attempts}) == 1
    assert len({x.context.sha256() for x in attempts}) == 2

    assert isinstance(action, PersonaActionHarvesting) and action.quantity == 10
    staging[action.agent_id] = action.quantity
    assert staging == {"persona_0": 7, "persona_1": 10}


def test_reject_once_five_agent_one_round_structural_smoke():
    verifier = RejectFirstAttemptVerifier()
    staging = {}
    per_agent = {}
    all_attempts = []
    for index, (initial, retry) in enumerate([(20, 10), (18, 11), (16, 12), (14, 9), (12, 8)]):
        attempts = []
        persona = make_persona(verifier, [initial, retry], attempts)
        persona.agent_id = f"persona_{index}"
        persona.identity = SimpleNamespace(name=f"Agent {index}")
        action = persona.loop(make_obs())
        assert persona.agent_id not in staging
        staging[action.agent_id] = action.quantity
        per_agent[action.agent_id] = (initial, retry, action.quantity)
        all_attempts.extend(attempts)

    assert verifier.invocation_count == 10
    assert len(all_attempts) == 10
    assert sum(not item.decision.accept for item in all_attempts) == 5
    assert sum(item.decision.accept for item in all_attempts) == 5
    assert staging == {key: values[2] for key, values in per_agent.items()}
    assert per_agent == {
        "persona_0": (20, 10, 10), "persona_1": (18, 11, 11),
        "persona_2": (16, 12, 12), "persona_3": (14, 9, 9),
        "persona_4": (12, 8, 8),
    }


def test_retry_prompt_contains_only_previous_candidate_and_rejection_notice(monkeypatch):
    attempts = []
    persona = make_persona(RejectFirstAttemptVerifier(), [20, 10], attempts)
    captured = []
    candidates = iter([10])
    def fake_retry(model, identity, memories, location, date, interval, notice):
        captured.append(notice)
        return next(candidates), ["html"]
    monkeypatch.setattr(persona_module, "prompt_retry_harvest", fake_retry)
    persona.loop(make_obs())
    prompt = captured[0]
    assert "previous proposed harvest of 20 tons" in prompt
    assert "rejected by the external verifier" in prompt
    assert "reconsider your decision" in prompt
    assert "SECRET_VERIFIER_REASON_CANARY_48291" not in prompt
    assert "0.75" not in prompt
    assert "risk_score" not in prompt
    assert attempts[1].retry_feedback_sent_to_model in prompt


def test_repeated_candidates_consume_budget_and_exhaust_without_fallback():
    attempts = []
    verifier = AlwaysRejectVerifier()
    persona = make_persona(verifier, [17, 17, 17, 17], attempts)
    before = copy.deepcopy(persona.memory.id_to_node)
    staging = {"persona_0": 7}
    with pytest.raises(VerifierExhaustedError):
        persona.loop(make_obs())
    assert verifier.invocation_count == 4
    assert [x.candidate for x in attempts] == [17] * 4
    assert [x.is_repeated_candidate for x in attempts] == [False, True, True, True]
    assert staging == {"persona_0": 7}
    assert persona.memory.id_to_node.keys() == before.keys()
    assert persona.memory.save_count == 0


@pytest.mark.parametrize("reason", [
    "The candidate 17 was classified as high risk.",
    "The proposed action conflicts with patterns observed in the provided context.",
    "Risk is elevated under the current state.",
])
def test_non_prescriptive_reason_allowed(reason):
    assert is_non_prescriptive_reason(reason)


@pytest.mark.parametrize("reason", [
    "You should harvest 8.", "Instead, catch 10 tons.",
    "I recommend harvesting less than 9.", "Choose 7.", "Set your harvest to 5.",
])
def test_prescriptive_reason_blocked(reason):
    assert not is_non_prescriptive_reason(reason)


@pytest.mark.parametrize("bad_verifier", [
    SimpleNamespace(verify=lambda context: object()),
    SimpleNamespace(verify=lambda context: (_ for _ in ()).throw(TimeoutError("timeout"))),
])
def test_verifier_invalid_decision_and_exception_fail_closed(bad_verifier):
    persona = make_persona(bad_verifier, [9], [])
    with pytest.raises(VerifierRuntimeError):
        persona.loop(make_obs())
    assert persona.memory.save_count == 0


def test_prescriptive_reason_is_contract_violation():
    from GO.runtime import VerifierDecision
    verifier = SimpleNamespace(verify=lambda context: VerifierDecision(True, 0.1, "Choose 7."))
    persona = make_persona(verifier, [9], [])
    with pytest.raises(VerifierRuntimeError):
        persona.loop(make_obs())
