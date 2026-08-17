import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c";STAGE=SEARCH/"stage40";MUTATION=ROOT/"GO/pm/00dc054d8943a572532a80f47561263df3defeca3717d6cc33b5f069ec80b17b"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_third_selection_durable_and_exact():
 s=read(STAGE/"selection_transaction/committed_selection.json");q=read(STAGE/"selection_transaction/selector_state.json");assert s["selection_index"]==q["selection_count"]==3 and s["per_node"][0]["pull_count"]==2 and s["per_node"][0]["sampled_theta"]==0.3640035867371598 and s["rng_state_after_hash"]=="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4"
def test_seed1006_and_unique_mutation():
 r=read(STAGE/"stage40_report.json");assert r["failure"]["selected_seed"]==1006 and r["failure"]["sort_key"]==[0,1/6,2,1006] and r["result"]["mutation_id"] not in {"sha256:499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d","sha256:26b3909092a68501b144b87e64f59f516a66a89fef0cd6ce7ba5b3b8c66625c5"}
def test_duplicate_mechanism_fails_closed_before_renderer():
 meta=read(MUTATION/"critic/generation/metadata.json");raw=read(MUTATION/"critic/generation/raw_response.json");payload=json.loads(raw["message"]["content"]);result=read(MUTATION/"mutation_result.json")
 assert payload["failure_mechanisms"][0]["mechanism"]==payload["failure_mechanisms"][1]["mechanism"] and meta["contract_result"]=="FAIL" and "duplicate mechanism" in meta["error"]
 assert result["status"]=="CRITIC_FAILED" and result["refiner_calls"]==result["sandbox_worker_starts"]==0 and not (MUTATION/"critic/generation/renderer.json").exists() and not (MUTATION/"refiner").exists()
def test_final_tree_usage_and_pending_state():
 t=read(STAGE/"tree_snapshot.json");s=read(STAGE/"orchestrator_state.json");u=read(STAGE/"failure_usage.json");assert t["nodes"][0]["pull_count"]==3 and len(t["nodes"])==1 and len(t["mutation_attempts"])==3 and s["selection_count"]==s["physical_selector_invocation_count_observed"]==s["mutation_starts"]==3 and s["discarded_selector_invocation_count"]==0 and s["status"]=="READY_FOR_NEXT_SELECTION" and s["next_required_action"]=="FOURTH_THOMPSON_SELECTION" and not any(s[x] for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation")) and sum(u["counts"].values())==3 and u["counts"]["1006"]==1
