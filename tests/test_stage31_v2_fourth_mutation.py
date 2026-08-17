import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
R=SEARCH/"stage31"
def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))

def test_selection_four_is_durable_and_completed():
    s=read(R/"selection_transaction/committed_selection.json"); q=read(R/"selection_transaction/selector_state.json"); c=read(R/"selection_transaction/selection_completion.json")
    assert s["selection_index"]==4 and s["per_node"][0]["sampled_theta"]==.16942627903816385
    assert s["rng_state_after_hash"]=="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d"
    assert q["selection_count"]==4 and c["status"]=="COMPLETED" and not (R/"selection_transaction/pending_selection.json").exists()

def test_stage31_counts_usage_and_no_continuation():
    state=read(R/"orchestrator_state.json"); tree=read(R/"tree_snapshot.json"); usage=read(R/"failure_usage.json")
    assert state["selection_count"]==4 and state["physical_selector_invocation_count_observed"]==6 and state["historical_discarded_selector_invocations"]==2
    assert state["mutation_starts"]==state["completed_mutations"]==4 and state["evaluations_consumed"]==1
    assert tree["nodes"][0]["pull_count"]==4 and len(tree["nodes"])==1 and len(tree["mutation_attempts"])==4
    assert all(usage["counts"][str(x)]==1 for x in (1000,1002,1006,1007)) and sum(usage["counts"].values())==4
    assert state["next_required_action"]=="FIFTH_THOMPSON_SELECTION" and not state["pending_child_evaluation"]

def test_mutation_four_is_finalized_without_repair():
    r=read(R/"mutation_result.json"); report=read(R/"stage31_report.json")
    assert r["status"] in {"SUCCESS","CRITIC_FAILED","REFINER_FAILED","STATIC_VALIDATION_FAILED","SANDBOX_VALIDATION_FAILED"}
    assert r["critic_calls"]<=1 and r["refiner_calls"]<=1 and r["sandbox_worker_starts"]==0
    assert report["path_preflight"]["deepest_length"]<=report["path_preflight"]["threshold"]==240

def test_prior_stage30_is_unchanged_at_three():
    state=read(SEARCH/"stage30/orchestrator_state.json"); assert state["selection_count"]==state["mutation_starts"]==state["completed_mutations"]==3
