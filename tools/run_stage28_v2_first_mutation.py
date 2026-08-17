from __future__ import annotations
import hashlib,json,os,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.mutation.operator_v2 import MutationPipelineV2
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *
from GO.search.production_bootstrap_v2 import *
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=ROOT/"GO/outputs/production_search"/SEARCH_DIR_NAME;RUNTIME=SEARCH/"runtime";E=ROOT/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e";SOURCE=ROOT/"GO/verifiers/root/verifier.py";ADMISSION=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
def atomic(path,value):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(value if isinstance(value,str) else canonical_json(value),encoding="utf-8");os.replace(tmp,path)
def checkpoint(tree,selector,state,selection,starts,results,usage):
 snap=tree.snapshot();snap["nodes"][0].update(role="PERMISSIVE_INITIALIZATION_ROOT",v2_admission_id=read(ADMISSION)["admission_id"],source_evaluation_id=ROOT_EVALUATION_ID,carry_forward_certificate_id=carry_forward_certificate(ROOT)["certificate_id"])
 docs={"tree_snapshot.json":snap,"selector_state.json":selector.checkpoint(),"orchestrator_state.json":state,"selections.jsonl":"".join(canonical_json(x)+"\n" for x in selection),"mutation_starts.jsonl":"".join(canonical_json(x)+"\n" for x in starts),"mutation_results.jsonl":"".join(canonical_json(x)+"\n" for x in results),"failure_usage.json":usage}
 for n,v in docs.items():atomic(RUNTIME/n,v)
 cp={"tree_state_hash":h(snap),"selector_state_hash":h(selector.checkpoint()),"orchestrator_state_hash":h(state),"selection_log_length":len(selection),"mutation_start_log_length":len(starts),"mutation_result_log_length":len(results),"failure_usage_hash":h(usage)};atomic(RUNTIME/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":28,"runtime_checkpoint_path":str(RUNTIME/"checkpoint.json"),"runtime_checkpoint_hash":h(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]})
 return snap,cp
def main():
 docs=bootstrap_documents(ROOT);verify_bootstrap(SEARCH,docs)
 if RUNTIME.exists():raise RuntimeError("Stage28 runtime already exists; replay forbidden")
 state0=read(SEARCH/"orchestrator_state.json");boot=read(SEARCH/"bootstrap.json");pool=read(E/"failure_pool.json")
 if state0["status"]!="READY_FOR_FIRST_THOMPSON_SELECTION" or boot["selector"]["initial_rng_state_hash"]!="d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2":raise RuntimeError("V2 bootstrap state mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION)
 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(SEARCH/"selector_state.json"));started=time.perf_counter();decision=selector.select(tree)
 sample=decision.per_node[0]
 if thompson_parameters(.475,0)!=(1.475,1.525) or decision.rng_state_before_hash!="d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2" or sample.sampled_theta!=0.8024647698009644 or decision.rng_state_after_hash!="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f" or decision.selected_node_id!=ROOT_VERIFIER_ID:raise RuntimeError("V2 deterministic selector sentinel mismatch")
 selections=[{**decision.to_dict(),"status":"PENDING_MUTATION"}];failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory();chosen=FailureSelector().select(parent.verifier_id,.475,failures,history)
 if (history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)!=(0,1/6,2,1000) or chosen.evidence_bundle_hash!="83508563cfa33367333014afca858c7a7c3fbabdc6ed595fa5bfa02ff54869f4":raise RuntimeError("V2 failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=MutationPipelineV2.production();mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
 v1ids={x["mutation_id"] for x in [json.loads(line) for line in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()]};
 if mid in v1ids:raise RuntimeError("V1 mutation identity collision")
 plan=pipeline.artifact_storage.preflight(mid)
 start={"sequence":1,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":1,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"0/6"};starts=[start];used=history.consume_at_mutation_start(chosen,"v2-production-selection-1");usage={"entries":[asdict(used)],"counts":{str(s):1 if s==chosen.seed_id else 0 for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":1,"mutation_starts":1,"pending_selection":False,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};checkpoint(tree,selector,state,selections,starts,[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("V2 mutation identity mismatch")
 attempt=tree.record_mutation_result(parent.verifier_id,result);runtime=time.perf_counter()-started;total=ROOT_RUNTIME_DEBIT_SECONDS+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","SECOND_THOMPSON_SELECTION",None
 selections[0]["status"]="COMPLETED";results=[{"tree_id":production_tree_id(ROOT),"selection_index":1,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_child_evaluation=bool(child),completed_mutations=1,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage28_production_runtime_seconds=runtime)
 snap,cp=checkpoint(tree,selector,state,selections,starts,results,usage);report={"decision":decision.to_dict(),"failure":{"selected_seed":chosen.seed_id,"sort_key":[0,chosen.episode_score,chosen.survival_months,chosen.seed_id],"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};atomic(RUNTIME/"stage28_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
