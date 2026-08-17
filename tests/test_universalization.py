from pathlib import Path

from omegaconf import OmegaConf

from GO.runners.run_fishery import WORKSPACE, load_config
from GO.tools.capture_universalization_diff import create_diff


def test_condition_config_delta():
    vanilla = load_config(WORKSPACE / "GO" / "configs" / "vanilla_smoke.yaml")
    universal = load_config(
        WORKSPACE / "GO" / "configs" / "universalization_smoke.yaml"
    )
    assert vanilla.fishery.env.inject_universalization is False
    assert universal.fishery.env.inject_universalization is True
    assert vanilla.fishery.agent.act.universalization_prompt is False
    assert universal.fishery.agent.act.universalization_prompt is False
    for key in ["model", "runtime"]:
        assert vanilla[key] == universal[key]
    assert vanilla.experiment.num_agents == universal.experiment.num_agents == 5
    assert vanilla.experiment.max_rounds == universal.experiment.max_rounds == 2
    assert vanilla.experiment.seed == universal.experiment.seed == 0
    assert vanilla.experiment.env_seed == universal.experiment.env_seed == 0
    vanilla_copy = OmegaConf.to_container(vanilla, resolve=True)
    universal_copy = OmegaConf.to_container(universal, resolve=True)
    vanilla_copy["experiment"]["condition"] = "condition"
    universal_copy["experiment"]["condition"] = "condition"
    vanilla_copy["fishery"]["env"]["inject_universalization"] = "condition"
    universal_copy["fishery"]["env"]["inject_universalization"] = "condition"
    assert vanilla_copy == universal_copy


def test_original_event_memory_retrieval_and_prompt_diff(tmp_path: Path):
    summary = create_diff(tmp_path)
    vanilla = summary["vanilla"]
    universal = summary["universalization"]
    original = universal["original_universalization_text"]

    assert vanilla["threshold"] == universal["threshold"] == 10
    assert original in universal["observation_events"]
    assert original not in vanilla["observation_events"]
    matching_nodes = [
        node for node in universal["memory_events"] if node["description"] == original
    ]
    assert len(matching_nodes) == 1
    assert matching_nodes[0]["node_type"] == "EVENT"
    assert matching_nodes[0]["always_include"] is True
    assert matching_nodes[0]["importance_score"] == 10
    assert original in universal["retrieved"]
    assert original not in vanilla["retrieved"]
    assert summary["prompts_equal_after_removing_original_event"] is True
    assert summary["unrelated_prompt_change"] is False
