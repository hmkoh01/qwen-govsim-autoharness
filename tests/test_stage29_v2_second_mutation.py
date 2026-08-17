import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf";R=SEARCH/"stage29";M=ROOT/"GO/pm/2cbcf29068fbeb9757fd97f13efa7adbb0a00ea021bd6f657ec3d23072aacd9b"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def test_selection_two_is_durable_and_completed():
 committed=read(R/"selection_transaction/committed_selection.json");completion=read(R/"selection_transaction/selection_completion.json");selector=read(R/"selection_transaction/selector_state.json")
 assert committed["selection_index"]==2 and committed["status"]=="PENDING_MUTATION" and completion["status"]=="COMPLETED"
 assert committed["rng_state_after_hash"]=="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128" and selector["selection_count"]==2
 assert not (R/"selection_transaction/pending_selection.json").exists()
def test_stage29_final_state_and_counters():
 state=read(R/"orchestrator_state.json");tree=read(R/"tree_snapshot.json");usage=read(R/"failure_usage.json")
 assert state["selection_count"]==2 and state["physical_selector_invocation_count_observed"]==4 and state["historical_discarded_selector_invocations"]==2
 assert state["mutation_starts"]==state["completed_mutations"]==2 and state["evaluations_consumed"]==1 and state["next_required_action"]=="THIRD_THOMPSON_SELECTION"
 assert tree["nodes"][0]["pull_count"]==2 and len(tree["nodes"])==1 and len(tree["mutation_attempts"])==2
 assert usage["counts"]["1000"]==usage["counts"]["1002"]==1 and sum(usage["counts"].values())==2
def test_mutation_two_is_finalized_critic_failure():
 result=read(R/"mutation_result.json");assert result["mutation_id"]=="sha256:2cbcf29068fbeb9757fd97f13efa7adbb0a00ea021bd6f657ec3d23072aacd9b" and result["status"]=="CRITIC_FAILED" and result["failure_code"]=="CriticV4ContractError"
 assert result["critic_calls"]==1 and result["refiner_calls"]==result["sandbox_worker_starts"]==0 and not result["admitted"]
def test_v4_metadata_and_storage_binding():
 meta=read(M/"critic/generation/metadata.json");assert meta["prompt_version"]=="critic-v4-diagnostic-only-constrained-refs" and meta["output_schema_version"]=="critic-diagnostic-v4" and meta["numeric_policy_firewall"]=="FAIL_CLOSED"
 report=read(R/"stage29_report.json");assert report["path_preflight"]["deepest_length"]<=report["path_preflight"]["threshold"]==240
def test_stage28_incident_remains_resolved_and_unchanged_semantics():
 incident=read(SEARCH/"runtime/incident_resolution.json");assert incident["status"]=="RESOLVED" and incident["committed_selection_count"]==1 and incident["physical_selector_invocation_count_observed"]==3
def test_no_child_evaluation_or_third_selection():
 state=read(R/"orchestrator_state.json");assert not state["pending_child_evaluation"] and state["evaluations_consumed"]==1
 assert read(R/"selector_state.json")["selection_count"]==2
