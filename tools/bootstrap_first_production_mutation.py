from __future__ import annotations
import hashlib,json,os,sys,time
from dataclasses import asdict
from pathlib import Path
os.environ.setdefault("HF_HUB_OFFLINE","1");os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.mutation import MutationPipeline
from GO.protocols import *
from GO.search import HypothesisTree,ThompsonNodeSelector
from GO.critic.evidence_schemas import canonical_json

TREE=PRODUCTION_TREE_ID;T=W/"GO/outputs/production_search"/TREE.removeprefix("sha256:")
E=W/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e"
S=W/"GO/verifiers/root/verifier.py";A=W/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
EXPECTED_AGG="fcb3a943ae4b442b3af56cb769cc711e2d24d83e8bebc9e34519ddc97235cd8e";EXPECTED_POOL="2786128423397a6f44defa6826269d4993a167b5439e97e3a91efd9d84125b53"
def h(v):return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def write(path,v):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(canonical_json(v),encoding="utf-8");tmp.replace(path)
def append(path,v):path.parent.mkdir(parents=True,exist_ok=True);open(path,"a",encoding="utf-8").write(canonical_json(v)+"\n")
def main():
 if T.exists():raise RuntimeError("production tree already exists; automatic replay forbidden")
 load_frozen_protocol(W/"GO/protocols/fishery_synthesis_train_v1.json")
 agg=json.loads((E/"aggregate.json").read_text(encoding="utf-8"));pooldoc=json.loads((E/"failure_pool.json").read_text(encoding="utf-8"));runtime=json.loads((E/"active_runtime_accounting.json").read_text(encoding="utf-8"));ref=json.loads((E/"root_train_evaluation_reference.json").read_text(encoding="utf-8"))
 if ref["aggregate_hash"]!=EXPECTED_AGG or pooldoc["failure_pool_hash"]!=EXPECTED_POOL or agg["heuristic"]!=.475 or agg["num_episodes"]!=10:raise RuntimeError("root evaluation immutable identity mismatch")
 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 T.mkdir(parents=True);write(T/"provenance.json",production_provenance_manifest())
 tree=HypothesisTree(TREE,SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(S));tree.record_train_evaluation(ROOT_VERIFIER_ID,agg["evaluation_id"],.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 initial_runtime=float(runtime["total_active_including_interrupted_estimate"]);initial_hash=tree.state_hash();selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);decision=selector.select(tree)
 append(T/"selections.jsonl",decision.to_dict())
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pooldoc["entries"]]
 usage=FailureUsageHistory();chosen=FailureSelector().select(ROOT_VERIFIER_ID,.475,failures,usage)
 if chosen.seed_id!=1000 or chosen.evidence_bundle_hash!="83508563cfa33367333014afca858c7a7c3fbabdc6ed595fa5bfa02ff54869f4":raise RuntimeError("failure selection mismatch")
 parent=ProductionVerifierArtifactAdapter().resolve(root,A);mi=ProductionMutationInputAdapter().build(parent,view,chosen)
 start={"sequence":1,"tree_id":TREE,"selection_index":decision.selection_index,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":EXPECTED_POOL,"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"status":"STARTED"}
 append(T/"mutation_starts.jsonl",start);record=usage.consume_at_mutation_start(chosen,"production-selection-1");append(T/"failure_usage.jsonl",asdict(record))
 started=time.perf_counter();result=MutationPipeline.production().mutate(parent,mi.evaluation_ref,mi.seed_id);mutation_runtime=time.perf_counter()-started
 append(T/"mutation_results.jsonl",{"tree_id":TREE,"selection_index":1,"production":True,**result.to_dict()});attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result)
 total=initial_runtime+mutation_runtime;remaining=48*3600-total
 snapshot=tree.snapshot();write(T/"tree_snapshot.json",snapshot);write(T/"selector_state.json",selector.checkpoint())
 pipeline_error=result.status=="PIPELINE_ERROR"
 state={"status":"FAILED" if pipeline_error else "PAUSED","pause_reason":"PIPELINE_ERROR" if pipeline_error else "MANUAL_STAGE_BOUNDARY","selection_calls":1,"evaluations_started":1,"evaluations_completed":1,"mutation_starts":1,"completed_mutations":1,"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":remaining,"root_admission_id":"sha256:629a4c8ab0812199722c4d3b596bbed3d75b6cc3b4739418295803970b232ce7","root_evaluation_id":agg["evaluation_id"],"aggregate_hash":EXPECTED_AGG,"failure_pool_hash":EXPECTED_POOL,"next_required_action":"EXPLICIT_RECOVERY_REQUIRED" if pipeline_error else ("CHILD_TRAIN_EVALUATION" if attempt.created_new_node else "NEXT_THOMPSON_SELECTION")}
 write(T/"orchestrator_state.json",state);step={"step_index":1,"tree_hash_before":initial_hash,"tree_hash_after":tree.state_hash(),"selected_parent_node_id":ROOT_VERIFIER_ID,"mutation_id":result.mutation_id,"mutation_status":result.status,"child_node_id":result.child_verifier_id if attempt.created_new_node else None,"child_created":attempt.created_new_node,"evaluation_calls":0,"artifact_path":result.artifact_path};append(T/"steps.jsonl",step)
 checkpoint={"tree_state_hash":tree.state_hash(),"selector_state_hash":h(selector.checkpoint()),"orchestrator_state_hash":h(state),"selection_log_length":1,"mutation_start_log_length":1,"mutation_result_log_length":1,"failure_usage_log_length":1,"evaluation_log_length":1};write(T/"checkpoint.json",checkpoint);print(json.dumps({"decision":decision.to_dict(),"chosen_failure":asdict(chosen),"usage":asdict(record),"result":result.to_dict(),"attempt":asdict(attempt),"state":state,"checkpoint":checkpoint},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
