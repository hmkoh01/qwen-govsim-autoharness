from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from GO.mutation import (MutationArtifactIntegrityError, MutationArtifactPathError,
                         MutationArtifactStorage)
from GO.mutation.storage import PLANNED_RELATIVE_PATHS, directory_hash
from GO.search.production_recovery import (ProductionRecoveryIntegrityError,
    RecoveredMutationReplayError, assert_mutation_not_replayable, dry_run_readiness,
    inspect_production_state, recover_consumed_failure)
from GO.search import HypothesisTree, ThompsonNodeSelector

TREE="00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96"
TREE_ID="sha256:"+TREE
MID="sha256:0fa42435dfdc66130ff3176901a66a23aa328398864dfa9244ea4cc859a72464"
RNG="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
ROOT=Path(__file__).resolve().parents[2]
PRODUCTION=ROOT/"GO/outputs/production_search"/TREE


def test_old_layout_unsafe_new_layout_safe_and_full_id(tmp_path):
    old=tmp_path/"GO/outputs/production_search"/TREE/"mutations"/(MID.removeprefix("sha256:")+".tmp-"+"f"*32)/"input/parent_verifier.py"
    # Add the real workspace prefix delta: this synthetic layout matches stage 18 components.
    assert len(str(old)) > len(str(tmp_path/"GO/pm/.tmp/0123456789abcdef/input/parent_verifier.py"))
    storage=MutationArtifactStorage(tmp_path/"GO/pm",path_limit=240,short_temps=True)
    plan=storage.preflight(MID)
    assert plan.deepest_length <= 240 and Path(plan.final_root).name==MID.removeprefix("sha256:")
    assert all(len(x)<=240 for x in plan.planned_paths)


def test_preflight_rejects_long_root_and_traversal(tmp_path):
    with pytest.raises(MutationArtifactPathError): MutationArtifactStorage(tmp_path/("x"*220),path_limit=240,short_temps=True).preflight(MID)
    for bad in ("sha256:../"+"a"*61,"C:/evil","sha256:"+"A"*64,"sha256:"+"a"*63):
        with pytest.raises(MutationArtifactPathError): MutationArtifactStorage(tmp_path).preflight(bad)


def _write_transaction(storage, mid, content="same"):
    temp,final=storage.begin(mid)
    for rel in PLANNED_RELATIVE_PATHS:
        path=temp/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(content,encoding="utf-8")
    storage.finalize(temp,final);return final


def test_fake_transaction_atomic_collision_and_idempotent_reuse(tmp_path):
    storage=MutationArtifactStorage(tmp_path/"pm",path_limit=240,short_temps=True)
    final=_write_transaction(storage,MID)
    assert (final/"input/parent_verifier.py").is_file() and (final/"validation/sandbox_validation.json").is_file()
    before=directory_hash(final)
    with pytest.raises(MutationArtifactIntegrityError): storage.begin(MID)
    assert directory_hash(final)==before
    # Finalize implements exact reuse and mismatch protection for concurrent transactions.
    other=MutationArtifactStorage(tmp_path/"pm",path_limit=240,short_temps=True)
    temp=other.root/".tmp"/"abcdef0123456789";temp.mkdir();
    for rel in PLANNED_RELATIVE_PATHS:
        p=temp/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("same",encoding="utf-8")
    other.finalize(temp,final);assert not temp.exists()
    temp=other.root/".tmp"/"abcdef0123456788";temp.mkdir();(temp/"different").write_text("x")
    with pytest.raises(MutationArtifactIntegrityError):other.finalize(temp,final)


@pytest.fixture
def search_copy(tmp_path):
    dst=tmp_path/TREE;shutil.copytree(PRODUCTION,dst)
    # Isolate this recovery regression from later production stages by restoring
    # a synthetic copy of the immutable stage-18 boundary.
    for name in ("selections.jsonl","mutation_starts.jsonl","mutation_results.jsonl","failure_usage.jsonl"):
        path=dst/name; path.write_text(path.read_text(encoding="utf-8").splitlines()[0]+"\n",encoding="utf-8")
    (dst/"recoveries.jsonl").unlink(missing_ok=True)
    snap=json.loads((dst/"tree_snapshot.json").read_text(encoding="utf-8"));snap["mutation_attempts"]=snap["mutation_attempts"][:1]
    snap["nodes"]=snap["nodes"][:1];snap["nodes"][0]["pull_count"]=1;snap["nodes"][0]["selected_for_refinement_count"]=1;snap["nodes"][0]["child_node_ids"]=[]
    (dst/"tree_snapshot.json").write_text(json.dumps(snap),encoding="utf-8")
    selector_tree=HypothesisTree(TREE_ID,snap["search_config_hash"]);selector_tree.create_root(snap["nodes"][0]["verifier_id"],snap["nodes"][0]["source_artifact_ref"])
    ev=snap["evaluations"][0];selector_tree.record_train_evaluation(ev["node_id"],ev["evaluation_id"],ev["heuristic"],num_episodes=ev["num_episodes"],survival_rate=ev["survival_rate"],mean_survival_months=ev["mean_survival_months"],verifier_failure_rate=ev["verifier_failure_rate"])
    selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.select(selector_tree)
    (dst/"selector_state.json").write_text(json.dumps(selector.checkpoint()),encoding="utf-8")
    state=json.loads((dst/"orchestrator_state.json").read_text(encoding="utf-8"));state.update(status="FAILED",pause_reason="PIPELINE_ERROR",next_required_action="EXPLICIT_RECOVERY_REQUIRED",selection_calls=1,mutation_starts=1,completed_mutations=1,evaluations_started=1,evaluations_completed=1)
    for key in ("approved_recovery_id","production_mutation_storage_layout","production_mutation_artifact_root","pending_selection_index","last_mutation_id","last_mutation_status","stage19_production_runtime_seconds"):state.pop(key,None)
    (dst/"orchestrator_state.json").write_text(json.dumps(state),encoding="utf-8")
    return dst


def _recover(root):
    return recover_consumed_failure(root,tree_id=TREE_ID,failed_mutation_id=MID,expected_rng_hash=RNG,
      old_storage_layout="tree-nested-full-id-tmp-full-uuid",new_storage_root=ROOT/"GO/pm")


def test_recovery_preserves_all_consumed_state_and_unblocks_without_calls(search_copy):
    before=inspect_production_state(search_copy);record=_recover(search_copy);after=inspect_production_state(search_copy)
    for key in ("root_pull","mutation_starts","completed_mutations","evaluations","seed1000_usage","selector_calls","rng_state_hash","failed_mutation_status"):
        assert before[key]==after[key]
    assert record["recovery_policy"]=="FAILED_ATTEMPT_CONSUMED_AND_CONTINUE"
    ready=dry_run_readiness(search_copy,failed_mutation_id=MID,expected_rng_hash=RNG)
    assert ready["next_action"]=="NEXT_THOMPSON_SELECTION" and ready["selector_calls"]==1
    with pytest.raises(RecoveredMutationReplayError):assert_mutation_not_replayable(search_copy,MID)


def test_duplicate_recovery_idempotent_conflict_rejected(search_copy):
    first=_recover(search_copy);before=(search_copy/"recoveries.jsonl").read_bytes();second=_recover(search_copy)
    assert first==second and (search_copy/"recoveries.jsonl").read_bytes()==before
    records=[json.loads(x) for x in (search_copy/"recoveries.jsonl").read_text(encoding="utf-8").splitlines()]
    records[0]["recovery_policy"]="ROLLBACK"
    (search_copy/"recoveries.jsonl").write_text("\n".join(json.dumps(x) for x in records)+"\n")
    with pytest.raises(ProductionRecoveryIntegrityError):_recover(search_copy)


@pytest.mark.parametrize("key,value",[("root_pull",0),("seed1000_usage",0),("selector_calls",0)])
def test_rollback_state_is_rejected(search_copy,key,value,monkeypatch):
    import GO.search.production_recovery as recovery
    real=recovery.inspect_production_state
    monkeypatch.setattr(recovery,"inspect_production_state",lambda root:{**real(root),key:value})
    with pytest.raises(ProductionRecoveryIntegrityError):_recover(search_copy)
