from pathlib import Path

from omegaconf import OmegaConf

from simulation.persona.common import PersonaAction, PersonaActionHarvesting
from simulation.scenarios.fishing.environment import FishingConcurrentEnv


def env_config():
    return OmegaConf.create(
        {
            "max_num_rounds": 2,
            "initial_resource_in_pool": 100,
            "num_agents": 5,
            "harvesting_order": "concurrent",
            "assign_resource_strategy": "stochastic",
            "inject_universalization": False,
        }
    )


def test_one_round_stages_five_then_allocates(tmp_path: Path):
    names = {
        "persona_0": "John",
        "persona_1": "Kate",
        "persona_2": "Jack",
        "persona_3": "Emma",
        "persona_4": "Luke",
    }
    env = FishingConcurrentEnv(env_config(), str(tmp_path), names)
    agent, obs = env.reset(seed=0)
    assert obs.current_resource_num == 100
    for index in range(5):
        assert env.phase == "lake"
        action = PersonaActionHarvesting(agent, "lake", 10)
        agent, obs, _, _ = env.step(action)
        if index < 4:
            assert env.phase == "lake"
        else:
            assert env.phase == "pool_after_harvesting"
    assert env.internal_global_state["wanted_resource"] == {
        f"persona_{i}": 10 for i in range(5)
    }
    assert sum(env.internal_global_state["last_collected_resource"].values()) == 50
    assert env.internal_global_state["resource_in_pool"] == 50


def test_vanilla_observation_has_no_universalization_event(tmp_path: Path):
    names = {f"persona_{i}": name for i, name in enumerate(["John", "Kate", "Jack", "Emma", "Luke"])}
    env = FishingConcurrentEnv(env_config(), str(tmp_path), names)
    _, obs = env.reset(seed=0)
    descriptions = [event.description for event in obs.events]
    assert len(descriptions) == 1
    assert "if everyone fishes more than" not in " ".join(descriptions)
