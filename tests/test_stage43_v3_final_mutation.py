import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c";STAGE=SEARCH/"stage43"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_sixth_selection_durable_and_exact():
 s=read(STAGE/"selection_transaction/committed_selection.json");q=read(STAGE/"selection_transaction/selector_state.json");assert s["selection_index"]==q["selection_count"]==6 and s["per_node"][0]["pull_count"]==5 and s["per_node"][0]["alpha"]==1.475 and s["per_node"][0]["beta"]==6.525 and s["per_node"][0]["sampled_theta"]==0.18383695266272776 and s["rng_state_after_hash"]=="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971"
def test_seed1009_terminal_readiness_and_budget_consumption():
 r=read(STAGE/"stage43_report.json");assert r["stage42_persisted_stop_reason"] is None and r["failure"]=={"selected_seed":1009,"sort_key":[0,1/3,4,1009],"bundle_hash":"ce4dae228a450677b14f0a433150845d09e3f09cca22100cdca7dd65a973238a"};assert all(v=="PASS" for k,v in r["readiness"].items() if k!="operator") and r["state"]["mutation_budget_consumed"]==r["state"]["mutation_budget_max"]==6 and r["state"]["mutation_start_guard"]=="CLOSED_BUDGET_EXHAUSTED"
def test_pipeline_gates_and_no_replay():
 r=read(STAGE/"stage43_report.json");m=Path(r["result"]["artifact_path"]);x=r["result"];assert x["critic_calls"]==1 and x["refiner_calls"]<=1 and r["selector_7_calls"]==r["additional_pipeline_calls"]==0
 if x["refiner_calls"]==0:assert not (m/"refiner").exists()
 if x["static_validation_passed"] is False:assert x["sandbox_worker_starts"]==0
def test_final_tree_and_terminal_or_child_branch():
 t=read(STAGE/"tree_snapshot.json");s=read(STAGE/"orchestrator_state.json");u=read(STAGE/"failure_usage.json");assert t["nodes"][0]["pull_count"]==6 and len(t["mutation_attempts"])==6 and s["selection_count"]==s["physical_selector_invocation_count_observed"]==s["mutation_starts"]==s["completed_mutations"]==6 and s["discarded_selector_invocation_count"]==0 and s["evaluations_consumed"]==1 and u["counts"]["1009"]==1 and u["counts"]["1003"]==0
 if len(t["nodes"])==1:assert (s["status"],s["stop_reason"],s["next_required_action"],s["pending_child_evaluation"])==("STOPPED_BUDGET","BUDGET_EXHAUSTED","NONE_SEARCH_TERMINATED",False)
 else:assert s["status"]=="READY_FOR_CHILD_EVALUATION" and s["stop_reason"] is None and s["next_required_action"]=="CHILD_TRAIN_1000_1009" and s["pending_child_evaluation"]
