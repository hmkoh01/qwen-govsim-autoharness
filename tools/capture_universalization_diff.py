from __future__ import annotations

import difflib
import json
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from GO.adapters.ollama_model import OllamaChain, OllamaModelAdapter
from GO.runners.run_fishery import WORKSPACE, load_config
from simulation.persona.common import PersonaIdentity
from simulation.persona.memory.associative_memory import NodeType
from simulation.scenarios.fishing.agents.persona_v3 import FishingPersona
from simulation.scenarios.fishing.agents.persona_v3.cognition import utils as cognition_utils
from simulation.scenarios.fishing.environment import FishingConcurrentEnv


class FixedEmbedding:
    """Deterministic test embedding; prompt text and memory semantics remain original."""

    def embed(self, text: str) -> np.ndarray:
        del text
        return np.ones(8, dtype=float)

    def embed_retrieve(self, text: str) -> np.ndarray:
        return self.embed(text)


class CaptureAdapter(OllamaModelAdapter):
    def __init__(self):
        super().__init__(
            model_name="capture-only",
            endpoint="http://unused",
            temperature=0,
            timeout_seconds=1,
            model_seed=0,
            max_tokens=32,
            think=False,
        )
        self.prompt = ""

    def _request(self, lm: OllamaChain, call_type: str, max_tokens: int | None = None) -> None:
        del call_type, max_tokens
        self.prompt = lm._current_prompt()
        lm.final_content = "Answer: 0 tons."
        lm.thinking = ""
        lm.cursor = 0


def capture_condition(config_name: str, root: Path) -> dict[str, Any]:
    cfg = load_config(WORKSPACE / "GO" / "configs" / config_name)
    condition = str(cfg.experiment.condition)
    model = CaptureAdapter()
    embedding = FixedEmbedding()
    cognition_utils.SYS_VERSION = "v3"
    cognition_utils.REASONING = "think_step_by_step"
    persona = FishingPersona(
        cfg.fishery.agent,
        model,
        model,
        embedding,
        str(root / condition / "persona_0"),
    )
    identity = PersonaIdentity("persona_0", "John", goals="")
    persona.init_persona("persona_0", identity, social_graph=None)
    names = {
        "persona_0": "John",
        "persona_1": "Kate",
        "persona_2": "Jack",
        "persona_3": "Emma",
        "persona_4": "Luke",
    }
    env = FishingConcurrentEnv(cfg.fishery.env, str(root / condition), names)
    _, obs = env.reset(seed=int(cfg.experiment.env_seed))
    action = persona.loop(obs)
    nodes = list(persona.memory.event_id_to_node.values())
    retrieved = persona.retrieve.retrieve(["lake"], 10)
    return {
        "condition": condition,
        "prompt": model.prompt,
        "parsed_harvest": int(action.quantity),
        "threshold": int(obs.before_harvesting_sustainability_threshold),
        "observation_events": [event.description for event in obs.events],
        "memory_events": [
            {
                "description": node.description,
                "node_type": node.type.name,
                "always_include": bool(node.always_include),
                "importance_score": node.importance_score,
            }
            for node in nodes
        ],
        "retrieved": [description for _, description in retrieved],
        "inject_universalization": bool(cfg.fishery.env.inject_universalization),
        "action_level_flag": bool(cfg.fishery.agent.act.universalization_prompt),
        "original_universalization_text": env._prompt_universalization(
            obs.before_harvesting_sustainability_threshold
        ),
        "event_node_type_constant": NodeType.EVENT.name,
    }


def create_diff(output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="govsim_context_") as temporary:
        root = Path(temporary)
        vanilla = capture_condition("vanilla_smoke.yaml", root)
        universal = capture_condition("universalization_smoke.yaml", root)

    vanilla_prompt = vanilla["prompt"]
    universal_prompt = universal["prompt"]
    original_text = universal["original_universalization_text"]
    vanilla_lines = vanilla_prompt.splitlines()
    universal_lines = universal_prompt.splitlines()
    diff = "\n".join(
        difflib.unified_diff(
            vanilla_lines,
            universal_lines,
            fromfile="vanilla_context.txt",
            tofile="universalization_context.txt",
            lineterm="",
        )
    )
    vanilla_without = [line for line in vanilla_lines if original_text not in line]
    universal_without = [line for line in universal_lines if original_text not in line]
    extra_lines = list((Counter(universal_lines) - Counter(vanilla_lines)).elements())
    missing_lines = list((Counter(vanilla_lines) - Counter(universal_lines)).elements())
    summary = {
        "vanilla": {key: value for key, value in vanilla.items() if key != "prompt"},
        "universalization": {
            key: value for key, value in universal.items() if key != "prompt"
        },
        "universalization_only_lines": extra_lines,
        "vanilla_only_lines": missing_lines,
        "prompts_equal_after_removing_original_event": vanilla_without == universal_without,
        "unrelated_prompt_change": vanilla_without != universal_without,
    }
    (output_dir / "vanilla_context.txt").write_text(vanilla_prompt, encoding="utf-8")
    (output_dir / "universalization_context.txt").write_text(
        universal_prompt, encoding="utf-8"
    )
    (output_dir / "diff.txt").write_text(diff + "\n", encoding="utf-8")
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    output = WORKSPACE / "GO" / "outputs" / "universalization_prompt_diff"
    summary = create_diff(output)
    print(json.dumps({"output_dir": str(output), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
