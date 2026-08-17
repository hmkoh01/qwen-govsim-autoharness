import copy,json
from pathlib import Path
import pytest
import GO.search.finalization_v2 as f
W=Path(__file__).resolve().parents[2];S=W/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
def docs():
 ss,st,rr,_=f.stage_docs(S);return [f.read(S/"stage33/orchestrator_state.json"),f.read(S/"stage33/tree_snapshot.json"),ss,st,rr,f.read(S/"stage33/failure_usage.json"),json.loads((S/"runtime/incidents.jsonl").read_text(encoding="utf-8").splitlines()[0]),f.read(S/"runtime/incident_resolution.json")]
def reject(i,change):
 d=copy.deepcopy(docs());change(d[i])
 with pytest.raises(f.V2FinalizationIntegrityError):f.validate_final_state(*d)
def test_exact_v2_finalization_and_idempotency():
 a=f.finalize_v2(W,S);b=f.finalize_v2(W,S);assert a["finalization_id"]==b["finalization_id"] and a["manifest_hash"]==b["manifest_hash"]
def test_final_state_root_results_nodes_guards():
 reject(0,lambda x:x.update(status="READY_FOR_NEXT_SELECTION"));reject(1,lambda x:x["nodes"][0].update(pull_count=5));reject(4,lambda x:x.pop());reject(1,lambda x:x["nodes"].append({"node_id":"child"}))
def test_selector_physical_discarded_guards():
 reject(0,lambda x:x.update(selection_count=5));reject(0,lambda x:x.update(physical_selector_invocation_count_observed=7));reject(0,lambda x:x.update(historical_discarded_selector_invocations=1))
def test_incident_and_runtime_diagnostics_required():
 reject(6,lambda x:x.update(stage28_original_verdict="PASS"));reject(6,lambda x:x.update(unmeasured_precommit_selector_compute=False));reject(7,lambda x:x.update(status="OPEN"));reject(0,lambda x:x.update(stage31_unmeasured_precommit_compute=False))
def test_failure_sequence_usage_and_rng_guards():
 reject(3,lambda x:x[0].update(selected_failure_seed=1003));reject(5,lambda x:x["counts"].update({"1003":1}));reject(2,lambda x:x[1].update(rng_state_before_hash="bad"));reject(2,lambda x:x[-1].update(rng_state_after_hash="bad"))
def test_freeze_blocks_selector_mutation_extension_and_protocol_change():
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v2_not_finalized(S)
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v2_not_finalized(S,requested_mutation_budget=7)
 p=f.read(S/"provenance.json");p["critic_prompt_version"]="changed"
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v2_not_finalized(S,provenance=p)
def test_artifact_tamper_and_conflict(monkeypatch):
 real=f.sha_file;monkeypatch.setattr(f,"sha_file",lambda p:"0"*64 if Path(p).name=="failure_pool.json" else real(p))
 with pytest.raises(f.V2FinalizationIntegrityError):f.finalize_v2(W,S)
def test_conflicting_finalization_is_rejected(monkeypatch):
 real=f.read
 def changed(path):
  value=real(path)
  if Path(path).name=="synthesis_final.json":value={**value,"synthesis_outcome":"CONFLICT"}
  return value
 monkeypatch.setattr(f,"read",changed)
 with pytest.raises(f.V2FinalizationIntegrityError):f.finalize_v2(W,S)
def test_runtime_ledger_is_consistent_but_physically_incomplete():
 r=f.read(S/"finalization/runtime_accounting.json");assert r["ledger_consistent"] is True and r["runtime_accounting_complete"] is False and len(r["unmeasured_compute_sources"])==2
