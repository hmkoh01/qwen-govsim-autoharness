import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf";R=SEARCH/"stage30";M=ROOT/"GO/pm/29775dba5ed1f37057f24288c64cec48867f6fffb67eac959e9b97544e96f936"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_selection_three_durable_and_completed():
 s=read(R/"selection_transaction/committed_selection.json");c=read(R/"selection_transaction/selection_completion.json");q=read(R/"selection_transaction/selector_state.json")
 assert s["selection_index"]==3 and s["per_node"][0]["sampled_theta"]==.3640035867371598 and s["rng_state_after_hash"]=="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4"
 assert c["status"]=="COMPLETED" and q["selection_count"]==3 and not (R/"selection_transaction/pending_selection.json").exists()
def test_stage30_state_counts_usage():
 state=read(R/"orchestrator_state.json");tree=read(R/"tree_snapshot.json");usage=read(R/"failure_usage.json")
 assert state["selection_count"]==3 and state["physical_selector_invocation_count_observed"]==5 and state["historical_discarded_selector_invocations"]==2
 assert state["mutation_starts"]==state["completed_mutations"]==3 and state["evaluations_consumed"]==1 and state["next_required_action"]=="FOURTH_THOMPSON_SELECTION"
 assert tree["nodes"][0]["pull_count"]==3 and len(tree["nodes"])==1 and len(tree["mutation_attempts"])==3
 assert all(usage["counts"][str(x)]==1 for x in (1000,1002,1006)) and sum(usage["counts"].values())==3
def test_mutation_three_critic_failure_finalized():
 r=read(R/"mutation_result.json");assert r["mutation_id"]=="sha256:29775dba5ed1f37057f24288c64cec48867f6fffb67eac959e9b97544e96f936" and r["status"]=="CRITIC_FAILED" and r["failure_code"]=="CriticV4ContractError"
 assert r["critic_calls"]==1 and r["refiner_calls"]==r["sandbox_worker_starts"]==0
def test_v4_and_storage_frozen():
 meta=read(M/"critic/generation/metadata.json");report=read(R/"stage30_report.json")
 assert meta["prompt_version"]=="critic-v4-diagnostic-only-constrained-refs" and meta["output_schema_version"]=="critic-diagnostic-v4" and meta["numeric_policy_firewall"]=="FAIL_CLOSED"
 assert report["path_preflight"]["deepest_length"]<=report["path_preflight"]["threshold"]==240
def test_prior_stage29_remains_two():
 state=read(SEARCH/"stage29/orchestrator_state.json");assert state["selection_count"]==state["mutation_starts"]==state["completed_mutations"]==2
def test_no_child_evaluation_or_fourth_selector():
 state=read(R/"orchestrator_state.json");assert not state["pending_child_evaluation"] and state["evaluations_consumed"]==1 and read(R/"selector_state.json")["selection_count"]==3
