import json
from pathlib import Path

from GO.runners.run_fishery import WORKSPACE


VANILLA = WORKSPACE / "GO" / "outputs" / "vanilla_two_round_final2"
UNIVERSAL = WORKSPACE / "GO" / "outputs" / "universalization_two_round_final"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_canonical_conditions_are_isolated_and_have_no_verifier():
    vanilla = read_json(VANILLA / "run_summary.json")
    universal = read_json(UNIVERSAL / "run_summary.json")
    assert vanilla["universalization"] is False
    assert universal["universalization"] is True
    assert vanilla["verifier"] is False
    assert universal["verifier"] is False
    assert vanilla["completed_rounds"] == universal["completed_rounds"] == 2
    vanilla_nodes = "\n".join(
        path.read_text(encoding="utf-8") for path in VANILLA.glob("persona_*/nodes.json")
    )
    universal_nodes = "\n".join(
        path.read_text(encoding="utf-8") for path in UNIVERSAL.glob("persona_*/nodes.json")
    )
    marker = "if everyone fishes more than"
    assert marker not in vanilla_nodes
    assert marker in universal_nodes


def test_round_two_harvest_render_contains_original_threshold_event():
    universal_log = read_json(UNIVERSAL / "log_env.json")
    vanilla_log = read_json(VANILLA / "log_env.json")
    universal_round_two = [
        row for row in universal_log if row.get("action") == "harvesting" and row.get("round") == 1
    ]
    vanilla_round_two = [
        row for row in vanilla_log if row.get("action") == "harvesting" and row.get("round") == 1
    ]
    assert len(universal_round_two) == len(vanilla_round_two) == 5
    marker = "if everyone fishes more than 9 tons"
    assert all(marker in str(row.get("html_interactions")) for row in universal_round_two)
    assert all("if everyone fishes more than" not in str(row.get("html_interactions")) for row in vanilla_round_two)
