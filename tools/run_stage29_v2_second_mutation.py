from __future__ import annotations
import json,os,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.mutation import MutationResult
from GO.mutation.operator_v2 import MutationPipelineV2
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory,FailureUsageRecord
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *
from GO.search.production_bootstrap_v2 import *
from GO.search.selection_transaction import DurableSelectionTransaction,prepare_live_mutation_dependencies
from GO.search.selector_incident import DISPOSITION
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=ROOT/"GO/outputs/production_search"/SEARCH_DIR_NAME;R28=SEARCH/"runtime";R29=SEARCH/"stage29";TX=R29/"selection_transaction";E=ROOT/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e";SOURCE=ROOT/"GO/verifiers/root/verifier.py";ADMISSION=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
def atomic(path,value):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(value if isinstance(value,str) else canonical_json(value),encoding="utf-8");os.replace(tmp,path)
def main():
 if R29.exists():raise RuntimeError("Stage29 already exists; replay forbidden")
 # Complete fallible dependency and state resolution before selector invocation.
 deps=prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:all(callable(x) for x in (atomic,canonical_json)))
 incident=read(R28/"incident_resolution.json");state0=read(R28/"orchestrator_state.json");tree0=read(R28/"tree_snapshot.json");results0=[json.loads(x) for x in (R28/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()];usage0=read(R28/"failure_usage.json");pool=read(E/"failure_pool.json");cert=read(ROOT/"GO/protocols/fishery_synthesis_train_v2_root_carry_forward.json");reference=read(SEARCH/"root_evaluation_reference.json")
 if incident!={"incident_id":"sha256:497e3a83dd1997f596977bda89dfac29de00c139da26d97cdbe86c0d610b60da","status":"RESOLVED","disposition":DISPOSITION,"committed_selection_count":1,"physical_selector_invocation_count_observed":3,"current_committed_rng_hash":"cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f","search_state":"READY_FOR_NEXT_SELECTION","next_required_action":"SECOND_THOMPSON_SELECTION","hardened_selection_transaction":"ENABLED"}:raise RuntimeError("Stage28R incident is not resolved")
 if state0["status"]!="READY_FOR_NEXT_SELECTION" or state0["selection_count"]!=1 or state0["mutation_starts"]!=1 or state0["completed_mutations"]!=1 or len(results0)!=1 or results0[0]["status"]!="CRITIC_FAILED" or tree0["nodes"][0]["pull_count"]!=1 or usage0["counts"]["1000"]!=1:raise RuntimeError("Stage28 committed state mismatch")
 if cert["certificate_id"]!=reference["carry_forward_certificate_id"]:raise RuntimeError("carry-forward reference mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];pipeline=MutationPipelineV2.production();v1ids={json.loads(x)["mutation_id"] for x in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()};writers=(atomic,directory_hash,MutationResult)
 if deps.status!="READY" or not all(callable(x) for x in writers):raise RuntimeError("hardened dependency barrier not READY")
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0);tree.record_mutation_result(root.node_id,MutationResult(**{k:results0[0][k] for k in MutationResult.__dataclass_fields__}))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(R28/"selector_state.json"));started=time.perf_counter()
 if thompson_parameters(.475,1)!=(1.475,2.525):raise RuntimeError("posterior mismatch")
 tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if selection["selection_index"]!=2 or sample["sampled_theta"]!=.24135501842857493 or selection["rng_state_before_hash"]!="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f" or selection["rng_state_after_hash"]!="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128":raise RuntimeError("selection #2 deterministic sentinel mismatch")
 # Everything below occurs after durable SelectionDecision and RNG checkpoint.
 history=FailureUsageHistory();history.records=[FailureUsageRecord(**x) for x in usage0["entries"]];chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/6,2,1002) or chosen.evidence_bundle_hash!="b084966e06bf0f88e3398f505bc85d1b6fb55e3105b4e2fe3c4f9ba9b7524ca7":raise RuntimeError("failure selection #2 mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
 if mid in v1ids or mid==results0[0]["mutation_id"]:raise RuntimeError("mutation replay/collision")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":2,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":2,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"1/6"};R29.mkdir(parents=True,exist_ok=True);atomic(R29/"mutation_start.json",start);used=history.consume_at_mutation_start(chosen,"v2-production-selection-2");usage={"entries":[*usage0["entries"],asdict(used)],"counts":{str(s):(1 if s in (1000,chosen.seed_id) else 0) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};atomic(R29/"failure_usage.json",usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
 attempt=tree.record_mutation_result(root.node_id,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","THIRD_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":2,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});state={**state0,"status":status,"next_required_action":next_action,"stop_reason":stop,"selection_count":2,"physical_selector_invocation_count_observed":4,"historical_discarded_selector_invocations":2,"mutation_starts":2,"completed_mutations":2,"pending_selection":False,"pending_mutation":False,"pending_child_evaluation":bool(child),"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":172800-total,"last_mutation_id":mid,"last_mutation_status":result.status,"stage29_production_runtime_seconds":runtime};snap=tree.snapshot();atomic(R29/"tree_snapshot.json",snap);atomic(R29/"selector_state.json",selector.checkpoint());atomic(R29/"orchestrator_state.json",state);row={"tree_id":production_tree_id(ROOT),"selection_index":2,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()};atomic(R29/"mutation_result.json",row);cp={"tree_state_hash":h(snap),"selector_state_hash":h(selector.checkpoint()),"orchestrator_state_hash":h(state),"mutation_start_hash":h(start),"mutation_result_hash":h(row),"failure_usage_hash":h(usage)};atomic(R29/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":29,"runtime_checkpoint_path":str(R29/"checkpoint.json"),"runtime_checkpoint_hash":h(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]});report={"preflight":"READY","selection":selection,"failure":{"seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};atomic(R29/"stage29_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
