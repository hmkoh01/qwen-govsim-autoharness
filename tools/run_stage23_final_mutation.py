from __future__ import annotations
import json,time
from dataclasses import asdict
from pathlib import Path
from run_stage22_fifth_mutation import *

M5="sha256:4fde7605d4bbae46ec096067e69a0acd91173e9a6fd57303084e200607fec576"
RNG23="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e"
BUNDLE23="ce4dae228a450677b14f0a433150845d09e3f09cca22100cdca7dd65a973238a"

def main():
 before=inspect_production_state(ROOT);state=read(ROOT/"orchestrator_state.json");results=lines(ROOT/"mutation_results.jsonl");starts=lines(ROOT/"mutation_starts.jsonl")
 statuses=["PIPELINE_ERROR","STATIC_VALIDATION_FAILED","CRITIC_FAILED","STATIC_VALIDATION_FAILED","STATIC_VALIDATION_FAILED"]
 if not (before["root_h"]==.475 and before["root_pull"]==5 and before["selection_count"]==5 and before["mutation_attempts"]==5 and before["completed_mutations"]==5 and before["selector_calls"]==5 and before["rng_state_hash"]==RNG23):raise RuntimeError("Stage23 final-budget preflight mismatch")
 if [x["status"] for x in results]!=statuses or len(starts)!=5 or state["status"]!="READY_FOR_NEXT_SELECTION" or state["next_required_action"]!="SIXTH_AND_FINAL_MUTATION_SELECTION":raise RuntimeError("history/final action mismatch")
 if before["active_runtime_consumed_seconds"]>=48*3600:raise RuntimeError("active runtime budget exhausted")
 if any(not any(r["selection_index"]==s["selection_index"] for r in results) for s in starts):raise RuntimeError("unresolved mutation-start")
 provenance=read(ROOT/"provenance.json");frozen={"protocol_version":PROTOCOL_VERSION,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"critic_prompt_version":"critic-v3-constrained-evidence-refs","refiner_prompt_version":"refiner-v5-context-v2","failure_selection_version":FAILURE_SELECTION_VERSION,"selector_type":"thompson","heuristic_weight":1.0}
 if any(provenance.get(k)!=v for k,v in frozen.items()) or provenance["budget"]!={"max_active_runtime_hours":48,"max_mutation_starts":6,"max_train_evaluations":7} or PRODUCTION_PROVENANCE_HASH!=TREE.removeprefix("sha256:"):raise RuntimeError("frozen provenance/budget mismatch")
 agg=read(E/"aggregate.json");pooldoc=read(E/"failure_pool.json")
 if h(agg)!=EXPECTED_AGG or pooldoc["failure_pool_hash"]!=EXPECTED_POOL:raise RuntimeError("root evaluation changed")
 tree=rebuild_tree();root=tree.get_node(tree.root_node_id)
 if thompson_parameters(root.train_heuristic,root.pull_count,1.0)!=(1.475,6.525):raise RuntimeError("sixth Thompson parameters mismatch")
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(ROOT/"selector_state.json"))
 production_started=time.perf_counter();decision=selector.select(tree)
 if decision.selection_index!=6 or decision.rng_state_before_hash!=RNG23 or decision.selected_node_id!=root.node_id:raise RuntimeError("selector continuation mismatch")
 append(ROOT/"selections.jsonl",{**decision.to_dict(),"status":"PENDING_MUTATION"});state.update(status="SELECTION_RECORDED",next_required_action="MUTATION_START",selection_calls=6,pending_selection_index=6);checkpoint(tree,selector,state)
 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);parent=ProductionVerifierArtifactAdapter().resolve(root,A)
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pooldoc["entries"]];usage=FailureUsageHistory();usage.records=[FailureUsageRecord(**x) for x in lines(ROOT/"failure_usage.jsonl")]
 chosen=FailureSelector().select(parent.verifier_id,root.train_heuristic,failures,usage);sort_key=(usage.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id);candidates=[(usage.count(x),x.episode_score,x.survival_months,x.seed_id) for x in failures]
 if sort_key!=(0,1/3,4,1009) or chosen.evidence_bundle_hash!=BUNDLE23:raise RuntimeError(f"unjustified failure selection {sort_key}; candidates={candidates}")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=MutationPipeline.production();mid=stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash,pipeline.critic_hash,pipeline.refiner_hash)
 if mid in {M1,M2,M3,M4,M5} or any(x["mutation_id"]==mid for x in results):raise RuntimeError("prior mutation replay")
 plan=pipeline.artifact_storage.preflight(mid)
 start={"sequence":6,"tree_id":TREE,"selection_index":6,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":EXPECTED_POOL,"mutation_id":mid,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"path_threshold":plan.threshold,"deepest_planned_path_length":plan.deepest_length,"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"mutation_budget_before":"5/6","status":"STARTED"}
 append(ROOT/"mutation_starts.jsonl",start);used=usage.consume_at_mutation_start(chosen,"production-selection-6");append(ROOT/"failure_usage.jsonl",asdict(used));state.update(status="MUTATION_STARTED",next_required_action="MUTATION_RESULT",mutation_starts=6);checkpoint(tree,selector,state)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
 runtime=time.perf_counter()-production_started;append(ROOT/"mutation_results.jsonl",{"tree_id":TREE,"selection_index":6,"production":True,"storage_layout_version":plan.layout_version,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()});attempt=tree.record_mutation_result(parent.verifier_id,result)
 total=before["active_runtime_consumed_seconds"]+runtime;remaining=48*3600-total
 if result.status=="PIPELINE_ERROR":status,stop,pause,next_action="FAILED",None,"PIPELINE_ERROR","EXPLICIT_RECOVERY_REQUIRED"
 elif attempt.created_new_node:status,stop,pause,next_action="READY_FOR_CHILD_EVALUATION",None,"MANUAL_STAGE_BOUNDARY","CHILD_TRAIN_1000_1009"
 else:status,stop,pause,next_action="STOPPED_BUDGET","BUDGET_EXHAUSTED","BUDGET_EXHAUSTED","NONE_SEARCH_TERMINATED"
 state.update(status=status,stop_reason=stop,pause_reason=pause,next_required_action=next_action,completed_mutations=6,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=remaining,pending_selection_index=None,last_mutation_id=mid,last_mutation_status=result.status,stage23_production_runtime_seconds=runtime,evaluations_started=1,evaluations_completed=1)
 checkpoint(tree,selector,state)
 report={"before":before,"decision":decision.to_dict(),"failure":{"seed":chosen.seed_id,"sort_key":sort_key,"bundle_hash":chosen.evidence_bundle_hash,"candidate_keys":candidates},"mutation_id":mid,"path_preflight":asdict(plan),"usage":asdict(used),"result":result.to_dict(),"attempt":asdict(attempt),"production_runtime":runtime,"total_runtime":total,"remaining_runtime":remaining,"state":state,"tree":tree.snapshot()};atomic(ROOT/"stage23_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
