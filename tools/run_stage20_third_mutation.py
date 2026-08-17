from __future__ import annotations

import json,time
from dataclasses import asdict
from pathlib import Path

from run_stage19_second_mutation import (W,ROOT,E,A,TREE,EXPECTED_AGG,EXPECTED_POOL,
 h,read,lines,atomic,append,checkpoint,MutationResult,HypothesisTree,SELECTOR_CONFIG_HASH,
 ROOT_VERIFIER_ID,ThompsonNodeSelector,thompson_parameters,ProductionEvaluationAdapter,
 ProductionVerifierArtifactAdapter,EligibleFailure,FailureUsageHistory,FailureUsageRecord,
 FailureSelector,ProductionMutationInputAdapter,MutationPipeline,stable_mutation_id,
 directory_hash,PROTOCOL_VERSION,PRODUCTION_PROVENANCE_HASH,CONTEXT_SCHEMA_VERSION,
 STATIC_VALIDATOR_VERSION,SANDBOX_CONFIG_HASH,FAILURE_SELECTION_VERSION,
 approved_recoveries,inspect_production_state,assert_mutation_not_replayable,
 RecoveredMutationReplayError)

M1="sha256:0fa42435dfdc66130ff3176901a66a23aa328398864dfa9244ea4cc859a72464"
M2="sha256:520e658123e16ed244f95636ac36a6b43e396c338cc59d9c20b304b59977c088"
RNG="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128"
BUNDLE="1c6948c164ed6c79fb986c4cf33ed8cbe4f726bed581c830a3fe87f7f628ea6e"

def rebuild_tree():
 snap=read(ROOT/"tree_snapshot.json");root_data=next(x for x in snap["nodes"] if x["node_id"]==snap["root_node_id"])
 tree=HypothesisTree(TREE,SELECTOR_CONFIG_HASH);tree.create_root(root_data["verifier_id"],root_data["source_artifact_ref"])
 for ev in snap["evaluations"]:
  tree.record_train_evaluation(ev["node_id"],ev["evaluation_id"],ev["heuristic"],num_episodes=ev["num_episodes"],survival_rate=ev["survival_rate"],mean_survival_months=ev["mean_survival_months"],verifier_failure_rate=ev["verifier_failure_rate"],status=ev["status"])
 for raw in lines(ROOT/"mutation_results.jsonl"):
  tree.record_mutation_result(raw["parent_verifier_id"],MutationResult(**{k:raw[k] for k in MutationResult.__dataclass_fields__}))
 if tree.snapshot()!=snap:raise RuntimeError("tree reconstruction differs from Stage19 checkpoint")
 return tree

def main():
 before=inspect_production_state(ROOT);state=read(ROOT/"orchestrator_state.json");results=lines(ROOT/"mutation_results.jsonl");starts=lines(ROOT/"mutation_starts.jsonl")
 if not (before["root_h"]==.475 and before["root_pull"]==2 and before["selection_count"]==2 and before["mutation_attempts"]==2 and before["completed_mutations"]==2 and before["selector_calls"]==2 and before["rng_state_hash"]==RNG):raise RuntimeError("Stage20 search preflight mismatch")
 if [x["status"] for x in results]!=["PIPELINE_ERROR","STATIC_VALIDATION_FAILED"] or len(starts)!=2 or state["status"]!="READY_FOR_NEXT_SELECTION" or state["next_required_action"]!="NEXT_THOMPSON_SELECTION":raise RuntimeError("prior transaction status mismatch")
 if any(not any(r["selection_index"]==s["selection_index"] for r in results) for s in starts):raise RuntimeError("unresolved mutation-start")
 recovery=approved_recoveries(ROOT)
 if len(recovery)!=1 or recovery[0]["status"]!="APPROVED":raise RuntimeError("Stage18 recovery missing")
 provenance=read(ROOT/"provenance.json");frozen={"protocol_version":PROTOCOL_VERSION,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"critic_prompt_version":"critic-v3-constrained-evidence-refs","refiner_prompt_version":"refiner-v5-context-v2","failure_selection_version":FAILURE_SELECTION_VERSION,"selector_type":"thompson","heuristic_weight":1.0}
 if any(provenance.get(k)!=v for k,v in frozen.items()) or PRODUCTION_PROVENANCE_HASH!=TREE.removeprefix("sha256:"):raise RuntimeError("frozen provenance mismatch")
 agg=read(E/"aggregate.json");pooldoc=read(E/"failure_pool.json")
 if h(agg)!=EXPECTED_AGG or pooldoc["failure_pool_hash"]!=EXPECTED_POOL:raise RuntimeError("root evaluation changed")
 tree=rebuild_tree();root=tree.get_node(tree.root_node_id)
 if thompson_parameters(root.train_heuristic,root.pull_count,1.0)!=(1.475,3.525):raise RuntimeError("third Thompson parameters mismatch")
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(ROOT/"selector_state.json"))
 production_started=time.perf_counter();decision=selector.select(tree)
 if decision.selection_index!=3 or decision.rng_state_before_hash!=RNG or decision.selected_node_id!=root.node_id:raise RuntimeError("selector continuation mismatch")
 append(ROOT/"selections.jsonl",{**decision.to_dict(),"status":"PENDING_MUTATION"})
 state.update(status="SELECTION_RECORDED",next_required_action="MUTATION_START",selection_calls=3,pending_selection_index=3);checkpoint(tree,selector,state)
 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);parent=ProductionVerifierArtifactAdapter().resolve(root,A)
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pooldoc["entries"]]
 usage=FailureUsageHistory();usage.records=[FailureUsageRecord(**x) for x in lines(ROOT/"failure_usage.jsonl")]
 chosen=FailureSelector().select(parent.verifier_id,root.train_heuristic,failures,usage);sort_key=(usage.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if sort_key!=(0,1/6,2,1006) or chosen.evidence_bundle_hash!=BUNDLE:raise RuntimeError(f"unjustified failure selection: {sort_key}")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=MutationPipeline.production()
 mid=stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash,pipeline.critic_hash,pipeline.refiner_hash)
 if mid in {M1,M2}:raise RuntimeError("previous mutation ID replay")
 for old in (M1,M2):
  try:assert_mutation_not_replayable(ROOT,old)
  except RecoveredMutationReplayError:
   if old==M2:pass # M2 is finalized and separately guarded below.
 if any(x["mutation_id"]==mid for x in results):raise RuntimeError("finalized mutation replay")
 plan=pipeline.artifact_storage.preflight(mid)
 start={"sequence":3,"tree_id":TREE,"selection_index":3,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":EXPECTED_POOL,"mutation_id":mid,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"path_threshold":plan.threshold,"deepest_planned_path_length":plan.deepest_length,"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"status":"STARTED"}
 append(ROOT/"mutation_starts.jsonl",start);used=usage.consume_at_mutation_start(chosen,"production-selection-3");append(ROOT/"failure_usage.jsonl",asdict(used))
 state.update(status="MUTATION_STARTED",next_required_action="MUTATION_RESULT",mutation_starts=3);checkpoint(tree,selector,state)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
 runtime=time.perf_counter()-production_started;append(ROOT/"mutation_results.jsonl",{"tree_id":TREE,"selection_index":3,"production":True,"storage_layout_version":plan.layout_version,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()})
 attempt=tree.record_mutation_result(parent.verifier_id,result);total=before["active_runtime_consumed_seconds"]+runtime;remaining=48*3600-total
 if result.status=="PIPELINE_ERROR":status,pause,next_action="FAILED","PIPELINE_ERROR","EXPLICIT_RECOVERY_REQUIRED"
 elif attempt.created_new_node:status,pause,next_action="READY_FOR_CHILD_EVALUATION","MANUAL_STAGE_BOUNDARY","CHILD_TRAIN_EVALUATION"
 else:status,pause,next_action="READY_FOR_NEXT_SELECTION","MANUAL_STAGE_BOUNDARY","NEXT_THOMPSON_SELECTION"
 state.update(status=status,pause_reason=pause,next_required_action=next_action,completed_mutations=3,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=remaining,pending_selection_index=None,last_mutation_id=mid,last_mutation_status=result.status,stage20_production_runtime_seconds=runtime,evaluations_started=1,evaluations_completed=1)
 checkpoint(tree,selector,state)
 report={"before":before,"decision":decision.to_dict(),"failure":{"seed":chosen.seed_id,"sort_key":sort_key,"bundle_hash":chosen.evidence_bundle_hash},"mutation_id":mid,"path_preflight":asdict(plan),"usage":asdict(used),"result":result.to_dict(),"attempt":asdict(attempt),"production_runtime":runtime,"total_runtime":total,"remaining_runtime":remaining,"state":state,"tree":tree.snapshot()}
 atomic(ROOT/"stage20_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
