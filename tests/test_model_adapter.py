from datetime import datetime

from pathfinder import assistant, user

from GO.adapters import OllamaModelAdapter
from simulation.persona.common import PersonaIdentity
from simulation.scenarios.fishing.agents.persona_v3.cognition import utils
from simulation.scenarios.fishing.agents.persona_v3.cognition.act_prompts import (
    prompt_action_choose_amount_of_fish_to_catch,
)


def adapter():
    return OllamaModelAdapter(
        model_name="qwen3:8b",
        endpoint="http://localhost:11434",
        temperature=0,
        timeout_seconds=120,
        model_seed=123,
        max_tokens=512,
        think=False,
    )


def test_gen_find_uses_final_content_only():
    model = adapter()
    lm = model.start_chain("test", "contract", "find_final")
    with user():
        lm += (
            "A lake has 100 tons and 5 agents. Reason about 10 tons each. "
            "Put only the final answer after Answer:. The final answer must be 10."
        )
    with assistant():
        lm = model.gen(lm, "reasoning", stop_regex=r"Answer:")
        lm = model.find(lm, name="option", regex=r"\d+", default_value="0")
    assert lm["option"] == "10"
    assert "10" in lm.final_content


def test_select_contract():
    model = adapter()
    lm = model.start_chain("test", "contract", "select")
    with user():
        lm += "Choose exactly one token from yes or no. Answer yes."
    with assistant():
        lm = model.select(lm, options=["yes", "no"], default_value="no", name="choice")
    assert lm["choice"] == "yes"


def test_original_fishery_harvest_prompt():
    utils.SYS_VERSION = "v3"
    model = adapter()
    value, _ = prompt_action_choose_amount_of_fish_to_catch(
        model,
        PersonaIdentity("persona_0", "John", goals=""),
        [],
        "lake",
        datetime(2024, 1, 1),
        "",
        range(0, 101),
        True,
    )
    assert isinstance(value, int)
    assert 0 <= value <= 100
