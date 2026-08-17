from __future__ import annotations
import json,os,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.mutation.schemas import MutationResult
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v4 import *
from GO.search.production_bootstrap_v4 import *
from GO.search.selection_transaction import DurableSelectionTransaction
from GO.search.selection_transaction_v4 import prepare_live_mutation_dependencies_v4
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree
SEARCH=ROOT/"GO/outputs/production_search"/production_tree_id(ROOT).removeprefix("sha256:");PRIOR=SEARCH/"stage49";OUT=SEARCH/"stage50";TX=OUT/"selection_transaction"
E=ROOT/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e";SOURCE=ROOT/"GO/verifiers/root/verifier.py";ADMISSION=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v4/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
MIDS=("sha256:2a32c97a9343d085eb901157efaf2e1e821061a15e452bec3bee162b89f993c9","sha256:c429f50e4ff889459239ca0e53276beb75c00094fcc732be2c2acdce433adff3")
def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp")
 with tmp.open("w",encoding="utf-8") as f:f.write(value if isinstance(value,str) else canonical_json(value));f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)
def persist(tree,selector,state,selections,starts,results,usage):
 snap=tree.snapshot();snap["nodes"][0].update(role="PERMISSIVE_INITIALIZATION_ROOT",v4_admission_id=V4_ADMISSION_ID,source_evaluation_id=ROOT_EVALUATION_ID,carry_forward_certificate_id=carry_forward_certificate(ROOT)["certificate_id"],evaluation_reference_id=read(SEARCH/"root_evaluation_reference.json")["evaluation_reference_id"],metric_origin="CARRIED_FORWARD_ROOT_TRAIN_METRIC")
 docs={"tree_snapshot.json":snap,"selector_state.json":selector.checkpoint(),"orchestrator_state.json":state,"selections.jsonl":"".join(canonical_json(x)+"\n" for x in selections),"mutation_starts.jsonl":"".join(canonical_json(x)+"\n" for x in starts),"mutation_results.jsonl":"".join(canonical_json(x)+"\n" for x in results),"failure_usage.json":usage}
 for n,v in docs.items():atomic(OUT/n,v)
 cp={"tree_state_hash":h(snap),"selector_state_hash":h(selector.checkpoint()),"orchestrator_state_hash":h(state),"failure_usage_hash":h(usage),"selection_log_length":len(selections),"mutation_start_log_length":len(starts),"mutation_result_log_length":len(results)};atomic(OUT/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":50,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":h(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]});return snap,cp
def prior_ids():
 ids=set(MIDS)
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf","6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):ids.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 return ids
def main():
 if OUT.exists():raise RuntimeError("Stage50 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v4(ROOT);verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");selector0=read(PRIOR/"selector_state.json");usage0=read(PRIOR/"failure_usage.json");pool=read(E/"failure_pool.json")
 results0=[read(ROOT/"GO/pm"/x.removeprefix("sha256:")/"mutation_result.json") for x in MIDS]
 for i,(mid,result) in enumerate(zip(MIDS,results0),1):
  base=ROOT/"GO/pm"/mid.removeprefix("sha256:");critic=read(base/"critic/generation/metadata.json");refiner=read(base/"refiner/generation/metadata.json");static=read(base/"validation/static_validation.json")
  if not(result["status"]=="STATIC_VALIDATION_FAILED" and result["failure_code"]=="INVALID_RETURN_SHAPE" and critic["contract_result"]=="PASS" and refiner["assembler_calls"]==1 and static["passed"] is False and result["sandbox_worker_starts"]==0):raise RuntimeError(f"Stage4{7+i} artifact mismatch")
 if not(state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["stop_reason"] is None and state0["next_required_action"]=="THIRD_THOMPSON_SELECTION" and state0["selection_count"]==2 and state0["physical_selector_invocation_count_observed"]==2 and state0["discarded_selector_invocation_count"]==0 and state0["active_runtime_consumed_seconds"]==15898.12225369997 and tree0["nodes"][0]["train_heuristic"]==.475 and tree0["nodes"][0]["pull_count"]==2 and len(tree0["nodes"])==1 and len(tree0["mutation_attempts"])==2 and usage0["counts"]["1000"]==usage0["counts"]["1002"]==1):raise RuntimeError("Stage49 state mismatch")
 if selector_rng_hash(selector0)!="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128":raise RuntimeError("Stage49 RNG mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for result in results0:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**result))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);began=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,2)!=(1.475,3.525) or selection["rng_state_before_hash"]!="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128" or sample["sampled_theta"]!=.3640035867371598 or selection["rng_state_after_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("V4 third selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for seed,index in ((1000,1),(1002,2)):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v4-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/6,2,1006) or chosen.evidence_bundle_hash!="1c6948c164ed6c79fb986c4cf33ed8cbe4f726bed581c830a3fe87f7f628ea6e":raise RuntimeError("V4 third failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
 if mid in prior_ids():raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":3,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":3,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"source_line_contract_hash":SOURCE_LINE_CONTRACT_HASH,"assembler_version":ASSEMBLER_VERSION,"assembler_hash":ASSEMBLER_CONFIG_HASH,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"2/6"}
 history.consume_at_mutation_start(chosen,"v4-production-selection-3");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":3,"physical_selector_invocation_count_observed":3,"mutation_starts":3,"pending_selection":False,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("V4 mutation identity mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-began;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","FOURTH_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":3,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";result_log=[{"tree_id":production_tree_id(ROOT),"selection_index":3,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=False,pending_child_evaluation=bool(child),completed_mutations=3,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage50_production_runtime_seconds=runtime);snap,cp=persist(tree,selector,state,[selection],[start],result_log,usage)
 bundle=read(Path(result.artifact_path)/"input/evidence_bundle.json");evidence_map={f"E{i+1}":x["evidence_id"] for i,x in enumerate(bundle["evidence_items"])};report={"preflight":deps.status,"transport_readiness":"PASS","assembler_readiness":"PASS","selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};atomic(OUT/"stage50_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
