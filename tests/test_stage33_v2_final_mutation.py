import json,pytest
from pathlib import Path
from GO.tools.run_stage33_v2_final_mutation import terminal_state,assert_mutation_start_allowed,MutationBudgetExhaustedError
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf";R=SEARCH/"stage33"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_final_selection_durable_and_no_seventh():
 s=read(R/"selection_transaction/committed_selection.json");q=read(R/"selector_state.json");assert s["selection_index"]==6 and s["per_node"][0]["sampled_theta"]==.18383695266272776 and s["rng_state_after_hash"]=="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971" and q["selection_count"]==6
 with pytest.raises(MutationBudgetExhaustedError):assert_mutation_start_allowed(6)
def test_no_child_terminal_budget_state():
 s=read(R/"orchestrator_state.json");t=read(R/"tree_snapshot.json");assert s["status"]=="STOPPED_BUDGET" and s["stop_reason"]=="BUDGET_EXHAUSTED" and s["next_required_action"]=="NONE_SEARCH_TERMINATED" and not s["mutation_seven_allowed"];assert t["nodes"][0]["pull_count"]==6 and len(t["nodes"])==1 and len(t["mutation_attempts"])==6
def test_final_usage_and_budget_counts():
 s=read(R/"orchestrator_state.json");u=read(R/"failure_usage.json");assert s["mutation_starts"]==s["completed_mutations"]==s["selection_count"]==6 and s["physical_selector_invocation_count_observed"]==8 and s["evaluations_consumed"]==1;assert all(u["counts"][str(x)]==1 for x in (1000,1002,1006,1007,1008,1009)) and u["counts"]["1003"]==0
def test_terminal_policy_child_and_pipeline_error():
 assert terminal_state("SUCCESS",True)==("READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None)
 assert terminal_state("PIPELINE_ERROR",False)==("FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR")
def test_report_persistence_and_prior_diagnostic():
 p=read(R/"stage33_report.json");s=read(R/"orchestrator_state.json");assert p["report_schema_readiness"]=="PASS" and p["report_recovery_replays_production"] is False and p["mutation_seven_guard"]=="ENABLED";assert s["stage31_unmeasured_precommit_compute"] is True
