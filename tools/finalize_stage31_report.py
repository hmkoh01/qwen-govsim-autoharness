import json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.tools.run_stage31_v2_fourth_mutation import SEARCH,OUT,read,atomic,hh
from GO.mutation.storage import directory_hash

def main():
    if (OUT/"stage31_report.json").exists(): raise RuntimeError("Stage31 report already finalized")
    selection=read(OUT/"selection_transaction/committed_selection.json"); start=read(OUT/"mutation_start.json"); usage=read(OUT/"failure_usage.json")
    result=read(OUT/"mutation_result.json"); state=read(OUT/"orchestrator_state.json"); tree=read(OUT/"tree_snapshot.json"); cp=read(OUT/"checkpoint.json")
    artifact=Path(result["artifact_path"]); evidence_map=read(artifact/"critic/generation/evidence_reference_map.json")
    plan={"layout_version":start["storage_layout_version"],"final_root":start["artifact_path"],"deepest_length":start["deepest_planned_path_length"],"threshold":start["path_threshold"]}
    report={"preflight":"READY","selection":selection,"failure":{"seed":start["selected_failure_seed"],"sort_key":[0,.25,3,1007],"bundle_hash":start["evidence_bundle_hash"],"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":result,"attempt":{"created_new_node":False,"mutation_status":result["status"]},"path_preflight":plan,"runtime_seconds":state["stage31_production_runtime_seconds"],"total_runtime_seconds":state["active_runtime_consumed_seconds"],"state":state,"tree":tree,"checkpoint_hash":hh(cp),"report_recovered_from_durable_artifacts":True,"additional_selector_calls":0,"additional_mutation_pipeline_calls":0}
    if directory_hash(artifact)!=result["artifact_hash"]: raise RuntimeError("Stage31 mutation artifact integrity mismatch")
    atomic(OUT/"stage31_report.json",report); print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
