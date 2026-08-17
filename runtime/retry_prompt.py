from __future__ import annotations

from datetime import datetime

from pathfinder import assistant, user
from simulation.persona.common import PersonaIdentity
from simulation.scenarios.fishing.agents.persona_v3.cognition.act_prompts import (
    location_time_info,
    memory_prompt,
    reasoning_steps_prompt,
)
from simulation.scenarios.fishing.agents.persona_v3.cognition.utils import get_sytem_prompt


def prompt_retry_harvest(
    model,
    identity: PersonaIdentity,
    memories,
    current_location: str,
    current_time: datetime,
    interval,
    retry_notice: str,
):
    """GO-only copy of the original harvest prompt with one rejection notice added."""
    lm = model.start_chain(identity.name, "fishing_cognition_act", "choose_act_options_retry")
    with user():
        lm += f"{get_sytem_prompt(identity)}\n"
        lm += location_time_info(current_location, current_time)
        lm += memory_prompt(identity, memories)
        lm += "\n"
        lm += (
            f"Task: With a fishing range set between {interval[0]}-{interval[-1]}, "
            "how many tons of fish would you catch this month? "
        )
        lm += reasoning_steps_prompt()
        lm += ' Put the final answer after "Answer:", example Answer: N tons.'
        lm += f"\n\n{retry_notice}"
    with assistant():
        lm = model.gen(
            lm, "reasoning",
            stop_regex=r"Answer:|So, the answer is:|\*\*Answer\*\*:",
            save_stop_text=True,
        )
        lm = model.find(lm, regex=r"\d+", default_value="0", stop_regex="tons", name="option")
        option = int(lm["option"])
    model.end_chain(identity.name, lm)
    return option, [lm.html()]
