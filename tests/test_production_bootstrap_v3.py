import json
import shutil
from pathlib import Path

import pytest

import GO.search.production_bootstrap_v3 as b
from GO.protocols.production_training import PRODUCTION_TREE_ID as V1_TREE
from GO.protocols.production_training_v2 import production_tree_id as v2_tree_id
from GO.protocols.production_training_v3 import (
    PROTOCOL_VERSION,
    ROOT_EVALUATION_ID,
    production_tree_id,
)


ROOT = Path(__file__).resolve().parents[2]
V3ROOT = ROOT / "GO/outputs/production_search" / production_tree_id(ROOT).removeprefix("sha256:")
V2ROOT = ROOT / "GO/outputs/production_search" / v2_tree_id(ROOT).removeprefix("sha256:")
V1ROOT = ROOT / "GO/outputs/production_search" / V1_TREE.removeprefix("sha256:")
V1AD = ROOT / "GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
V2AD = ROOT / "GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"


def reject(overrides):
    with pytest.raises(b.ProductionBootstrapV3IntegrityError):
        b.bootstrap_documents(ROOT, overrides)


def test_exact_bootstrap_state():
    tree = b.read(V3ROOT / "tree_snapshot.json")
    state = b.read(V3ROOT / "orchestrator_state.json")
    root = tree["nodes"][0]
    assert len(tree["nodes"]) == len(tree["evaluations"]) == 1
    assert (root["role"], root["evaluation_status"], root["train_heuristic"], root["pull_count"]) == ("PERMISSIVE_INITIALIZATION_ROOT", "EVALUATED", 0.475, 0)
    assert state["status"] == "READY_FOR_FIRST_THOMPSON_SELECTION"
    assert state["next_required_action"] == "FIRST_THOMPSON_SELECTION" and state["stop_reason"] is None
    assert not any(state[x] for x in ("pending_selection", "pending_mutation", "pending_recovery", "pending_child_evaluation"))


def test_fresh_selector_empty_journals_and_projection():
    selector = b.read(V3ROOT / "selector_state.json")
    assert selector["selection_count"] == 0 and selector["config"]["rng_seed"] == 0
    assert b.selector_rng_hash(selector) == b.INITIAL_RNG_HASH
    assert b.thompson_parameters(0.475, 0, 1.0) == (1.475, 1.525)
    assert all((V3ROOT / name).read_text(encoding="utf-8") == "" for name in ("selections.jsonl", "mutation_starts.jsonl", "mutation_results.jsonl"))


def test_reference_usage_and_budgets():
    ref = b.read(V3ROOT / "root_evaluation_reference.json")
    usage = b.read(V3ROOT / "failure_usage.json")
    state = b.read(V3ROOT / "orchestrator_state.json")
    assert ref["source_evaluation_id"] == ROOT_EVALUATION_ID and ref["target_protocol_version"] == PROTOCOL_VERSION
    assert [x["seed_id"] for x in usage["entries"]] == list(b.ELIGIBLE_SEEDS) and {x["usage_count"] for x in usage["entries"]} == {0}
    assert (state["evaluations_consumed"], state["mutation_starts"], state["active_runtime_consumed_seconds"]) == (1, 0, 15850.547649)


def test_cross_protocol_guards():
    with pytest.raises(b.ProductionBootstrapV3IntegrityError):
        b.load_protocol_tree(V3ROOT, "fishery-synthesis-train-v2", v2_tree_id(ROOT))
    for old in (V1ROOT, V2ROOT):
        with pytest.raises(b.ProductionBootstrapV3IntegrityError):
            b.load_protocol_tree(old, PROTOCOL_VERSION, production_tree_id(ROOT))


@pytest.mark.parametrize("path", [V1AD, V2AD])
def test_old_admissions_rejected(path):
    reject({"admission_path": path})


def test_carry_certificate_tamper_rejected(monkeypatch):
    original = b.read
    def altered(path):
        value = original(path)
        if Path(path).name == "fishery_synthesis_train_v3_root_carry_forward.json":
            value["reuse_allowed"] = False
        return value
    monkeypatch.setattr(b, "read", altered)
    reject({})


@pytest.mark.parametrize("overrides", [
    {"aggregate_hash": "bad"}, {"failure_pool_hash": "bad"}, {"root_h": 0.5}, {"root_n": 1},
    {"root_role": "LEARNED"}, {"root_status": "PENDING_EVALUATION"}, {"seed_count": 9},
    {"eligible_count": 6}, {"failure_usage": {"1000": 1}}, {"evaluations_consumed": 0},
    {"mutation_starts": 1}, {"active_runtime": 15991.092768100047}, {"selection_count": 1},
])
def test_initial_state_tamper_rejected(overrides):
    reject(overrides)


def test_rng_contamination_rejected():
    final_states = (
        V1ROOT / "selector_state.json",
        V2ROOT / "stage33/selector_state.json",
    )
    for old in final_states:
        reject({"selector_state": b.read(old)})


def test_idempotent_without_rng_advance():
    before = b.read(V3ROOT / "selector_state.json")
    result = b.bootstrap_v3(ROOT)
    assert result["reused"] and before == b.read(V3ROOT / "selector_state.json")
    assert result["bootstrap_id"] == b.read(V3ROOT / "bootstrap.json")["bootstrap_id"]


def test_conflicting_bootstrap_rejected(tmp_path):
    copy = tmp_path / "tree"
    shutil.copytree(V3ROOT, copy)
    tree = b.read(copy / "tree_snapshot.json")
    tree["nodes"][0]["pull_count"] = 1
    (copy / "tree_snapshot.json").write_text(json.dumps(tree), encoding="utf-8")
    with pytest.raises(b.ProductionBootstrapV3IntegrityError):
        b.verify_bootstrap(copy, b.bootstrap_documents(ROOT))
