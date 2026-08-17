from __future__ import annotations

import hashlib,json,os,sys,time
from dataclasses import asdict
from pathlib import Path

W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()

from GO.critic.evidence_schemas import canonical_json
from GO.mutation import MutationPipeline,MutationResult,MutationArtifactStorage
from GO.mutation.pipeline import stable_mutation_id
from GO.mutation.storage import directory_hash
from GO.protocols import *
from GO.protocols.failure_selection import FailureUsageRecord
from GO.search import HypothesisTree,ThompsonNodeSelector
from GO.search.thompson import thompson_parameters
from GO.search.production_recovery import (RecoveredMutationReplayError,approved_recoveries,
 assert_mutation_not_replayable,dry_run_readiness,inspect_production_state)

TREE=PRODUCTION_TREE_ID;ROOT=W/"GO/outputs/production_search"/TREE.removeprefix("sha256:")
E=W/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e"
A=W/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
OLD_MID="sha256:0fa42435dfdc66130ff3176901a66a23aa328398864dfa9244ea4cc859a72464"
EXPECTED_RNG="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
EXPECTED_AGG="fcb3a943ae4b442b3af56cb769cc711e2d24d83e8bebc9e34519ddc97235cd8e"
EXPECTED_POOL="2786128423397a6f44defa6826269d4993a167b5439e97e3a91efd9d84125b53"

def h(v):return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def lines(path):return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x]
def atomic(path,value):
 path=Path(path);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(canonical_json(value),encoding="utf-8");os.replace(tmp,path)
def append(path,value):
 with Path(path).open("a",encoding="utf-8") as f:f.write(canonical_json(value)+"\n");f.flush();os.fsync(f.fileno())

def rebuild_tree():
 snap=read(ROOT/"tree_snapshot.json");node=snap["nodes"][0]
 tree=HypothesisTree(TREE,SELECTOR_CONFIG_HASH);tree.create_root(node["verifier_id"],node["source_artifact_ref"])
 ev=snap["evaluations"][0];tree.record_train_evaluation(node["node_id"],ev["evaluation_id"],ev["heuristic"],num_episodes=ev["num_episodes"],survival_rate=ev["survival_rate"],mean_survival_months=ev["mean_survival_months"],verifier_failure_rate=ev["verifier_failure_rate"])
 first=lines(ROOT/"mutation_results.jsonl")[0];tree.record_mutation_result(node["node_id"],MutationResult(**{k:first[k] for k in MutationResult.__dataclass_fields__}))
 if tree.snapshot()!=snap:raise RuntimeError("tree reconstruction differs from immutable checkpoint")
 return tree

def checkpoint(tree,selector,state):
 atomic(ROOT/"tree_snapshot.json",tree.snapshot());atomic(ROOT/"selector_state.json",selector.checkpoint());atomic(ROOT/"orchestrator_state.json",state)
 old=read(ROOT/"checkpoint.json");old.update(tree_state_hash=tree.state_hash(),selector_state_hash=h(selector.checkpoint()),orchestrator_state_hash=h(state),
   selection_log_length=len(lines(ROOT/"selections.jsonl")),mutation_start_log_length=len(lines(ROOT/"mutation_starts.jsonl")),mutation_result_log_length=len(lines(ROOT/"mutation_results.jsonl")),failure_usage_log_length=len(lines(ROOT/"failure_usage.jsonl")),evaluation_log_length=len(tree.evaluations),recovery_log_length=len(approved_recoveries(ROOT)))
 atomic(ROOT/"checkpoint.json",old)

def main():
 readiness=dry_run_readiness(ROOT,failed_mutation_id=OLD_MID,expected_rng_hash=EXPECTED_RNG);before=inspect_production_state(ROOT)
 recovery=approved_recoveries(ROOT)
 if len(recovery)!=1 or recovery[0]["status"]!="APPROVED" or recovery[0]["recovery_policy"]!="FAILED_ATTEMPT_CONSUMED_AND_CONTINUE":raise RuntimeError("approved recovery missing")
 provenance=read(ROOT/"provenance.json")
 frozen={"protocol_version":PROTOCOL_VERSION,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,
  "sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"critic_prompt_version":"critic-v3-constrained-evidence-refs",
  "refiner_prompt_version":"refiner-v5-context-v2","failure_selection_version":FAILURE_SELECTION_VERSION,"selector_type":"thompson","heuristic_weight":1.0}
 if any(provenance.get(k)!=v for k,v in frozen.items()) or PRODUCTION_PROVENANCE_HASH!=TREE.removeprefix("sha256:"):raise RuntimeError("frozen production provenance mismatch")
 if before["root_h"]!=.475 or before["root_pull"]!=1 or before["mutation_attempts"]!=1 or before["evaluations"]!=1:raise RuntimeError("tree preflight mismatch")
 try:assert_mutation_not_replayable(ROOT,OLD_MID)
 except RecoveredMutationReplayError:pass
 else:raise RuntimeError("previous failed mutation replay guard is not enabled")
 agg=read(E/"aggregate.json");pooldoc=read(E/"failure_pool.json")
 if h(agg)!=EXPECTED_AGG or pooldoc["failure_pool_hash"]!=EXPECTED_POOL:raise RuntimeError("root evaluation/failure pool changed")
 tree=rebuild_tree();root=tree.get_node(tree.root_node_id)
 if thompson_parameters(root.train_heuristic,root.pull_count,1.0)!=(1.475,2.525):raise RuntimeError("second Thompson parameters mismatch")
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(ROOT/"selector_state.json"))
 production_started=time.perf_counter();decision=selector.select(tree)
 if decision.selection_index!=2 or decision.rng_state_before_hash!=EXPECTED_RNG or decision.selected_node_id!=root.node_id:raise RuntimeError("selector continuation mismatch")
 selection={**decision.to_dict(),"status":"PENDING_MUTATION"};append(ROOT/"selections.jsonl",selection)
 state=read(ROOT/"orchestrator_state.json");state.update(status="SELECTION_RECORDED",next_required_action="MUTATION_START",selection_calls=2,pending_selection_index=2)
 checkpoint(tree,selector,state)

 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);parent=ProductionVerifierArtifactAdapter().resolve(root,A)
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pooldoc["entries"]]
 usage=FailureUsageHistory();usage.records=[FailureUsageRecord(**x) for x in lines(ROOT/"failure_usage.jsonl")]
 chosen=FailureSelector().select(parent.verifier_id,root.train_heuristic,failures,usage)
 sort_key=(usage.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if sort_key!=(0,1/6,2,1002) or chosen.evidence_bundle_hash!="b084966e06bf0f88e3398f505bc85d1b6fb55e3105b4e2fe3c4f9ba9b7524ca7":raise RuntimeError(f"unexpected failure selection: {sort_key}")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen)
 pipeline=MutationPipeline.production();new_mid=stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash,pipeline.critic_hash,pipeline.refiner_hash)
 if new_mid==OLD_MID:raise RuntimeError("failed mutation ID replay")
 assert_mutation_not_replayable(ROOT,new_mid)
 plan=pipeline.artifact_storage.preflight(new_mid)
 start={"sequence":2,"tree_id":TREE,"selection_index":2,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,
  "evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":EXPECTED_POOL,"mutation_id":new_mid,"storage_layout_version":plan.layout_version,
  "artifact_path":plan.final_root,"path_threshold":plan.threshold,"deepest_planned_path_length":plan.deepest_length,
  "protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"status":"STARTED"}
 append(ROOT/"mutation_starts.jsonl",start)
 used=usage.consume_at_mutation_start(chosen,"production-selection-2");append(ROOT/"failure_usage.jsonl",asdict(used))
 state.update(status="MUTATION_STARTED",next_required_action="MUTATION_RESULT",mutation_starts=2)
 checkpoint(tree,selector,state)

 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=new_mid:raise RuntimeError("mutation result identity mismatch")
 production_runtime=time.perf_counter()-production_started
 result_record={"tree_id":TREE,"selection_index":2,"production":True,"storage_layout_version":plan.layout_version,
  "artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}
 append(ROOT/"mutation_results.jsonl",result_record)
 attempt=tree.record_mutation_result(parent.verifier_id,result)
 total=float(before["active_runtime_consumed_seconds"])+production_runtime;remaining=48*3600-total
 if result.status=="PIPELINE_ERROR":status,pause,next_action="FAILED","PIPELINE_ERROR","EXPLICIT_RECOVERY_REQUIRED"
 elif attempt.created_new_node:status,pause,next_action="READY_FOR_CHILD_EVALUATION","MANUAL_STAGE_BOUNDARY","CHILD_TRAIN_EVALUATION"
 else:status,pause,next_action="READY_FOR_NEXT_SELECTION","MANUAL_STAGE_BOUNDARY","NEXT_THOMPSON_SELECTION"
 state.update(status=status,pause_reason=pause,next_required_action=next_action,completed_mutations=2,active_runtime_consumed_seconds=total,
  remaining_active_runtime_seconds=remaining,pending_selection_index=None,last_mutation_id=new_mid,last_mutation_status=result.status,
  stage19_production_runtime_seconds=production_runtime,evaluations_started=1,evaluations_completed=1)
 checkpoint(tree,selector,state)
 report={"preflight":readiness,"decision":decision.to_dict(),"failure":{"seed":chosen.seed_id,"sort_key":sort_key,"bundle_hash":chosen.evidence_bundle_hash},
  "mutation_id":new_mid,"path_preflight":asdict(plan),"usage":asdict(used),"result":result.to_dict(),"attempt":asdict(attempt),
  "production_runtime":production_runtime,"total_runtime":total,"remaining_runtime":remaining,"state":state,"tree":tree.snapshot()}
 atomic(ROOT/"stage19_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
