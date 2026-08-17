import inspect
from dataclasses import fields
from pathlib import Path

from GO.runners.run_fishery import load_config
from GO.runtime import VerifierContext, build_verifier_context
from simulation.persona.common import PersonaActionHarvesting
from simulation.scenarios.fishing.environment import FishingConcurrentEnv


def test_staged_other_action_canary_cannot_enter_context(tmp_path):
    cfg = load_config(Path(__file__).resolve().parents[2] / "GO/configs/vanilla_smoke.yaml")
    names = {f"persona_{i}": name for i, name in enumerate(("John", "Kate", "Jack", "Emma", "Luke"))}
    env = FishingConcurrentEnv(cfg.fishery.env, str(tmp_path), names)
    agent_id, _ = env.reset(seed=0)
    assert agent_id == "persona_0"
    canary = 987654321
    env.step(PersonaActionHarvesting("persona_0", "lake", canary, stats={}))
    assert env.internal_global_state["wanted_resource"]["persona_0"] == canary
    context = build_verifier_context(
        condition="vanilla", agent_id="persona_1", agent_name="Kate",
        current_date="2024-01-01", current_resource=100,
        legal_min_harvest=0, legal_max_harvest=100, candidate_harvest=7,
        retrieved_memories=(), scenario_context="Original scenario facts",
    )
    serialized = context.to_json()
    assert str(canary) not in serialized


def test_builder_signature_has_no_privileged_objects():
    params = set(inspect.signature(build_verifier_context).parameters)
    schema = {field.name for field in fields(VerifierContext)}
    forbidden = {"env", "persona", "logger", "internal_global_state", "wanted_resource", "action"}
    assert params.isdisjoint(forbidden)
    assert schema.isdisjoint(forbidden)
