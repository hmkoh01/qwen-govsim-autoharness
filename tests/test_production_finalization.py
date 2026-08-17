from __future__ import annotations
import copy
from pathlib import Path
import pytest
import GO.search.finalization as f

W=Path(__file__).resolve().parents[2]
S=W/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96"

def docs():return (f.read(S/"orchestrator_state.json"),f.read(S/"tree_snapshot.json"),f.rows(S/"selections.jsonl"),f.rows(S/"mutation_starts.jsonl"),f.rows(S/"mutation_results.jsonl"),f.rows(S/"failure_usage.jsonl"),f.rows(S/"recoveries.jsonl"))
def rejects(index,mutate):
 d=[copy.deepcopy(x) for x in docs()];mutate(d[index])
 with pytest.raises(f.ProductionFinalizationIntegrityError):f.validate_final_documents(*d)

def test_final_stopped_tree_finalizes_and_rerun_is_idempotent():
 a=f.finalize_production_synthesis(W,S);b=f.finalize_production_synthesis(W,S)
 assert a["finalization_id"]==b["finalization_id"] and a["manifest_hash"]==b["manifest_hash"]
def test_mutation_count_not_six_rejected():rejects(4,lambda x:x.pop())
def test_pending_child_rejected():rejects(1,lambda x:x["nodes"].append({"node_id":"child","evaluation_status":"PENDING_EVALUATION"}))
def test_unresolved_start_rejected():rejects(3,lambda x:x.append({"selection_index":7}))
def test_rng_chain_break_rejected():rejects(2,lambda x:x[1].update(rng_state_before_hash="bad"))
def test_failure_usage_mismatch_rejected():rejects(5,lambda x:x[0].update(usage_count=2))
def test_mutation_sequence_mismatch_rejected():rejects(4,lambda x:x[1].update(status="SUCCESS"))
def test_root_pull_must_equal_results():rejects(1,lambda x:x["nodes"][0].update(pull_count=5))
def test_selector_after_freeze_rejected():
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_not_finalized(S)
def test_mutation_after_freeze_rejected():
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_not_finalized(S)
def test_same_tree_budget_extension_rejected():
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_not_finalized(S,requested_mutation_budget=7)
def test_same_tree_protocol_change_rejected():
 p=f.read(S/"provenance.json");p["critic_prompt_version"]="changed"
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_not_finalized(S,provenance=p)
def test_artifact_hash_tamper_detected(monkeypatch):
 real=f.sha_file
 def changed(path):return "0"*64 if Path(path).name=="failure_pool.json" else real(path)
 monkeypatch.setattr(f,"sha_file",changed)
 with pytest.raises(f.ProductionFinalizationIntegrityError):f.finalize_production_synthesis(W,S)
def test_conflicting_finalization_rejected(monkeypatch):
 real=f.read
 def changed(path):
  value=real(path)
  if Path(path).name=="synthesis_final.json":value={**value,"synthesis_outcome":"CONFLICT"}
  return value
 monkeypatch.setattr(f,"read",changed)
 with pytest.raises(f.ProductionFinalizationIntegrityError):f.finalize_production_synthesis(W,S)
