import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c";STAGE=SEARCH/"stage41"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_fourth_selection_durable_and_exact():
 s=read(STAGE/"selection_transaction/committed_selection.json");q=read(STAGE/"selection_transaction/selector_state.json");assert s["selection_index"]==q["selection_count"]==4 and s["per_node"][0]["pull_count"]==3 and s["per_node"][0]["alpha"]==1.475 and s["per_node"][0]["beta"]==4.525 and s["per_node"][0]["sampled_theta"]==0.16942627903816385 and s["rng_state_after_hash"]=="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d"
def test_seed1007_and_readiness_contracts():
 r=read(STAGE/"stage41_report.json");assert r["failure"]=={"selected_seed":1007,"sort_key":[0,0.25,3,1007],"bundle_hash":"8a9a42122101d48a95db6cb8dde0b20504c8f3f353539391baf7ce874380be4e"};assert r["readiness"]["duplicate_mechanism"]==r["readiness"]["duplicate_safety_property"]=="FAIL_CLOSED"
def test_pipeline_gates_and_raw_source():
 r=read(STAGE/"stage41_report.json");m=Path(r["result"]["artifact_path"]);result=r["result"];assert result["critic_calls"]==1 and result["refiner_calls"]<=1 and result["sandbox_worker_starts"]>=0
 if result["refiner_calls"]==0:assert not (m/"refiner").exists()
 if (m/"refiner/generation/candidate_verifier.py").exists():
  source=(m/"refiner/generation/candidate_verifier.py").read_text(encoding="utf-8");assert source and "def verify" in source
 if result["static_validation_passed"] is False:assert result["sandbox_worker_starts"]==0 and not (m/"validation/sandbox_validation.json").exists()
def test_final_tree_budget_and_stop_boundary():
 t=read(STAGE/"tree_snapshot.json");s=read(STAGE/"orchestrator_state.json");u=read(STAGE/"failure_usage.json");assert t["nodes"][0]["pull_count"]==4 and len(t["mutation_attempts"])==4 and s["selection_count"]==s["physical_selector_invocation_count_observed"]==s["mutation_starts"]==s["completed_mutations"]==4 and s["discarded_selector_invocation_count"]==0 and s["evaluations_consumed"]==1 and u["counts"]["1007"]==1
 assert s["next_required_action"] in {"FIFTH_THOMPSON_SELECTION","CHILD_TRAIN_1000_1009"} and not s["pending_selection"] and not s["pending_mutation"] and not s["pending_recovery"]
