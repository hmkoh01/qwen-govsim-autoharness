import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c";STAGE=SEARCH/"stage42"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_fifth_selection_durable_and_exact():
 s=read(STAGE/"selection_transaction/committed_selection.json");q=read(STAGE/"selection_transaction/selector_state.json");assert s["selection_index"]==q["selection_count"]==5 and s["per_node"][0]["pull_count"]==4 and s["per_node"][0]["alpha"]==1.475 and s["per_node"][0]["beta"]==5.525 and s["per_node"][0]["sampled_theta"]==0.49273351713663044 and s["rng_state_after_hash"]=="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e"
def test_stage41_stop_seed1008_and_readiness():
 r=read(STAGE/"stage42_report.json");assert r["stage41_persisted_stop_reason"] is None and r["failure"]=={"selected_seed":1008,"sort_key":[0,0.25,3,1008],"bundle_hash":"807ccd8d8dc6f17e7eaa5c8a0de66c9bd4b0e51dc50e53fe65229300843d0128"};assert r["readiness"]["invalid_json"]==r["readiness"]["duplicate_mechanism"]==r["readiness"]["duplicate_safety_property"]=="FAIL_CLOSED"
def test_pipeline_gates_and_raw_source():
 r=read(STAGE/"stage42_report.json");m=Path(r["result"]["artifact_path"]);x=r["result"];assert x["critic_calls"]==1 and x["refiner_calls"]<=1
 if x["refiner_calls"]==0:assert not (m/"refiner").exists()
 if x["static_validation_passed"] is False:assert x["sandbox_worker_starts"]==0 and not (m/"validation/sandbox_validation.json").exists()
def test_final_tree_budget_and_stop_boundary():
 t=read(STAGE/"tree_snapshot.json");s=read(STAGE/"orchestrator_state.json");u=read(STAGE/"failure_usage.json");assert t["nodes"][0]["pull_count"]==5 and len(t["mutation_attempts"])==5 and s["selection_count"]==s["physical_selector_invocation_count_observed"]==s["mutation_starts"]==s["completed_mutations"]==5 and s["discarded_selector_invocation_count"]==0 and s["evaluations_consumed"]==1 and s["stop_reason"] is None and u["counts"]["1008"]==1
 assert s["next_required_action"] in {"SIXTH_AND_FINAL_THOMPSON_SELECTION","CHILD_TRAIN_1000_1009"} and not s["pending_selection"] and not s["pending_mutation"] and not s["pending_recovery"]
