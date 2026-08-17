import copy,json
from pathlib import Path
import pytest
import GO.search.finalization_v3 as f
W=Path(__file__).resolve().parents[2];S=W/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"
def docs():
 ss,st,rr,_=f.stage_docs(S);return [f.read(S/"stage43/orchestrator_state.json"),f.read(S/"stage43/tree_snapshot.json"),ss,st,rr,f.read(S/"stage43/failure_usage.json")]
def reject(i,change):
 d=copy.deepcopy(docs());change(d[i])
 with pytest.raises(f.V3FinalizationIntegrityError):f.validate_final_state(*d)
def test_exact_finalization_and_idempotency():
 a=f.finalize_v3(W,S);b=f.finalize_v3(W,S);assert a["finalization_id"]==b["finalization_id"] and a["manifest_hash"]==b["manifest_hash"]
def test_terminal_root_result_node_pending_budget_guards():
 reject(0,lambda x:x.update(status="READY_FOR_NEXT_SELECTION"));reject(1,lambda x:x["nodes"][0].update(pull_count=5));reject(4,lambda x:x.pop());reject(1,lambda x:x["nodes"].append({"evaluation_status":"PENDING_EVALUATION"}));reject(0,lambda x:x.update(mutation_budget_consumed=5))
def test_selector_and_failure_guards():
 reject(0,lambda x:x.update(selection_count=5));reject(0,lambda x:x.update(physical_selector_invocation_count_observed=5));reject(0,lambda x:x.update(discarded_selector_invocation_count=1));reject(3,lambda x:x[0].update(selected_failure_seed=1003));reject(5,lambda x:x["counts"].update({"1003":1}))
def test_rng_guards():
 reject(2,lambda x:x[1].update(rng_state_before_hash="bad"));reject(2,lambda x:x[-1].update(rng_state_after_hash="bad"))
def test_freeze_blocks_selector_mutation_extension_and_protocol_change():
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v3_not_finalized(S)
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v3_not_finalized(S,requested_mutation_budget=7)
 p=f.read(W/"GO/protocols/fishery_synthesis_train_v3.json");p["critic_prompt_version"]="changed"
 with pytest.raises(f.SearchAlreadyFinalizedError):f.assert_v3_not_finalized(S,provenance=p)
def test_funnels_runtime_and_no_candidate():
 o=S/"finalization";c=f.read(o/"critic_v5_funnel.json");r=f.read(o/"refiner_static_funnel.json");t=f.read(o/"runtime_accounting.json");n=f.read(o/"NO_ADMITTED_VERIFIER.json")
 assert (c["critic_calls"],c["json_valid_outputs"],c["critic_contract_passes"])==(6,4,2) and (r["refiner_calls"],r["static_calls"],r["sandbox_calls"])==(2,2,0) and t["runtime_budget_ledger_complete"] and not t["unmeasured_v3_compute_present"] and n["admitted_verifier_id"] is None
def test_artifact_rng_runtime_tamper_detection(monkeypatch):
 real=f.sha_file;monkeypatch.setattr(f,"sha_file",lambda p:"0"*64 if Path(p).name in {"mutation_result.json","selector_state.json","stage43_report.json"} else real(p))
 with pytest.raises(f.V3FinalizationIntegrityError):f.finalize_v3(W,S)
def test_conflicting_finalization_rejected(monkeypatch):
 real=f.read
 def changed(p):
  v=real(p)
  if Path(p).name=="synthesis_final.json":v={**v,"synthesis_outcome":"CONFLICT"}
  return v
 monkeypatch.setattr(f,"read",changed)
 with pytest.raises(f.V3FinalizationIntegrityError):f.finalize_v3(W,S)
