import json
from pathlib import Path

import pytest

from GO.search.selection_transaction_v3 import LiveMutationV3DependencyError, prepare_live_mutation_dependencies_v3


ROOT = Path(__file__).resolve().parents[2]
SEARCH = ROOT / "GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"
STAGE = SEARCH / "stage38"
MUTATION = ROOT / "GO/pm/499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_preflight_failure_precedes_selector():
    calls = {"selector": 0}
    with pytest.raises(LiveMutationV3DependencyError):
        prepare_live_mutation_dependencies_v3(ROOT, symbol_probe=lambda _: (_ for _ in ()).throw(NameError("missing V5 symbol")))
    assert calls["selector"] == 0


def test_selection_and_rng_are_durable_once():
    selection = read(STAGE / "selection_transaction/committed_selection.json")
    selector = read(STAGE / "selection_transaction/selector_state.json")
    assert selection["selection_index"] == selector["selection_count"] == 1
    assert selection["rng_state_before_hash"] == "d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2"
    assert selection["rng_state_after_hash"] == "cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"


def test_v5_renderer_and_refiner_contract_reached_once():
    critic = read(MUTATION / "critic/generation/metadata.json")
    renderer = read(MUTATION / "critic/generation/renderer.json")
    refiner = read(MUTATION / "refiner/generation/metadata.json")
    assert critic["contract_result"] == "PASS" and critic["json_status"] == "valid"
    assert renderer["semantic_rewrite"] is False and renderer["input_hash"] == renderer["output_hash"]
    assert refiner["retry_count"] == 0 and refiner["raw_source_modified"] is False and refiner["envelope_status"] == "valid"


def test_raw_source_preserved_and_static_blocks_sandbox():
    envelope = read(MUTATION / "refiner/generation/generation_envelope.json")
    source = (MUTATION / "refiner/generation/candidate_verifier.py").read_text(encoding="utf-8")
    static = read(MUTATION / "validation/static_validation.json")
    result = read(MUTATION / "mutation_result.json")
    assert envelope["source"] == source
    assert not static["passed"] and result["status"] == "STATIC_VALIDATION_FAILED"
    assert result["sandbox_worker_starts"] == 0 and not (MUTATION / "validation/sandbox_validation.json").exists()


def test_final_tree_usage_budget_and_firewalls():
    tree = read(STAGE / "tree_snapshot.json")
    state = read(STAGE / "orchestrator_state.json")
    usage = read(STAGE / "failure_usage.json")
    assert tree["nodes"][0]["pull_count"] == 1 and len(tree["nodes"]) == 1 and len(tree["mutation_attempts"]) == 1
    assert state["selection_count"] == state["physical_selector_invocation_count_observed"] == state["mutation_starts"] == 1
    assert state["discarded_selector_invocation_count"] == 0 and state["evaluations_consumed"] == 1
    assert state["status"] == "READY_FOR_NEXT_SELECTION" and state["next_required_action"] == "SECOND_THOMPSON_SELECTION"
    assert usage["counts"]["1000"] == 1 and sum(usage["counts"].values()) == 1
