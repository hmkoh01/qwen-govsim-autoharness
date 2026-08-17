import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf";R=SEARCH/"stage32"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_selection_five_durable_and_complete():
 s=read(R/"selection_transaction/committed_selection.json");q=read(R/"selection_transaction/selector_state.json");assert s["selection_index"]==5 and s["per_node"][0]["sampled_theta"]==.49273351713663044 and s["rng_state_after_hash"]=="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e" and q["selection_count"]==5 and not (R/"selection_transaction/pending_selection.json").exists()
def test_stage32_counts_usage_budget_and_no_continuation():
 s=read(R/"orchestrator_state.json");t=read(R/"tree_snapshot.json");u=read(R/"failure_usage.json");assert s["selection_count"]==5 and s["physical_selector_invocation_count_observed"]==7 and s["historical_discarded_selector_invocations"]==2 and s["mutation_starts"]==s["completed_mutations"]==5 and s["evaluations_consumed"]==1;assert t["nodes"][0]["pull_count"]==5 and len(t["nodes"])==1 and len(t["mutation_attempts"])==5;assert all(u["counts"][str(x)]==1 for x in (1000,1002,1006,1007,1008)) and sum(u["counts"].values())==5;assert s["next_required_action"]=="SIXTH_AND_FINAL_THOMPSON_SELECTION"
def test_result_and_report_are_finalized_once():
 r=read(R/"mutation_result.json");p=read(R/"stage32_report.json");assert r["status"] in {"SUCCESS","CRITIC_FAILED","REFINER_FAILED","STATIC_VALIDATION_FAILED","SANDBOX_VALIDATION_FAILED"};assert r["critic_calls"]<=1 and r["refiner_calls"]<=1 and p["report_schema_readiness"]=="PASS" and p["report_recovery_replays_production"] is False;assert p["persistence_order"]==["MutationResult","tree.record_mutation_result","selection_completion","current_checkpoint","stage32_report"]
def test_stage31_diagnostic_and_state_immutable():
 s=read(SEARCH/"stage31/orchestrator_state.json");assert s["stage31_unmeasured_precommit_compute"] is True and s["selection_count"]==s["mutation_starts"]==s["completed_mutations"]==4
