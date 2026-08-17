import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SEARCH=ROOT/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"
STAGE=SEARCH/"stage39";MUTATION=ROOT/"GO/pm/26b3909092a68501b144b87e64f59f516a66a89fef0cd6ce7ba5b3b8c66625c5"
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def test_second_selection_immediate_durability_and_rng():
 selection=read(STAGE/"selection_transaction/committed_selection.json");selector=read(STAGE/"selection_transaction/selector_state.json")
 assert selection["selection_index"]==selector["selection_count"]==2 and selection["per_node"][0]["pull_count"]==1
 assert selection["per_node"][0]["sampled_theta"]==0.24135501842857493 and selection["rng_state_after_hash"]=="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128"
def test_second_failure_and_unique_mutation():
 report=read(STAGE/"stage39_report.json");assert report["failure"]["selected_seed"]==1002 and report["failure"]["sort_key"]==[0,1/6,2,1002]
 assert report["result"]["mutation_id"]!="sha256:499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d"
def test_v5_renderer_refiner_and_raw_source():
 critic=read(MUTATION/"critic/generation/metadata.json");renderer=read(MUTATION/"critic/generation/renderer.json");refiner=read(MUTATION/"refiner/generation/metadata.json");envelope=read(MUTATION/"refiner/generation/generation_envelope.json")
 assert critic["contract_result"]=="PASS" and critic["json_status"]=="valid" and renderer["input_hash"]==renderer["output_hash"] and not renderer["semantic_rewrite"]
 assert refiner["retry_count"]==0 and not refiner["raw_source_modified"] and envelope["source"]==(MUTATION/"refiner/generation/candidate_verifier.py").read_text(encoding="utf-8")
def test_static_failure_stops_sandbox_and_finalizes_tree():
 static=read(MUTATION/"validation/static_validation.json");result=read(MUTATION/"mutation_result.json");tree=read(STAGE/"tree_snapshot.json");state=read(STAGE/"orchestrator_state.json");usage=read(STAGE/"failure_usage.json")
 assert not static["passed"] and result["status"]=="STATIC_VALIDATION_FAILED" and result["sandbox_worker_starts"]==0 and not (MUTATION/"validation/sandbox_validation.json").exists()
 assert tree["nodes"][0]["pull_count"]==2 and len(tree["nodes"])==1 and len(tree["mutation_attempts"])==2
 assert state["selection_count"]==state["physical_selector_invocation_count_observed"]==state["mutation_starts"]==2 and state["status"]=="READY_FOR_NEXT_SELECTION"
 assert usage["counts"]["1000"]==usage["counts"]["1002"]==1 and sum(usage["counts"].values())==2
