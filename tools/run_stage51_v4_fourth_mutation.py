from __future__ import annotations
import json,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
import GO.tools.run_stage50_v4_third_mutation as prior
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
SEARCH=ROOT/"GO/outputs/production_search"/production_tree_id(ROOT).removeprefix("sha256:");PREVIOUS=SEARCH/"stage50";OUT=SEARCH/"stage51";TX=OUT/"selection_transaction";prior.OUT=OUT
E=prior.E;SOURCE=prior.SOURCE;ADMISSION=prior.ADMISSION
MIDS=prior.MIDS+("sha256:d2006789d35f51be9f8e4f540bbc77abbd3b0ede58db50053fc3fab88202a907",)
def main():
 if OUT.exists():raise RuntimeError("Stage51 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v4(ROOT);verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PREVIOUS/"orchestrator_state.json");tree0=read(PREVIOUS/"tree_snapshot.json");selector0=read(PREVIOUS/"selector_state.json");usage0=read(PREVIOUS/"failure_usage.json");pool=read(E/"failure_pool.json");results0=[read(ROOT/"GO/pm"/x.removeprefix("sha256:")/"mutation_result.json") for x in MIDS]
 expected=(("STATIC_VALIDATION_FAILED","INVALID_RETURN_SHAPE",1,1,1),("STATIC_VALIDATION_FAILED","INVALID_RETURN_SHAPE",1,1,1),("CRITIC_FAILED","CriticV5ContractError",1,0,0))
 for mid,result,want in zip(MIDS,results0,expected):
  base=ROOT/"GO/pm"/mid.removeprefix("sha256:");critic=read(base/"critic/generation/metadata.json");assembler=int((base/"refiner/generation/assembly.json").exists());static=int((base/"validation/static_validation.json").exists())
  if (result["status"],result["failure_code"],result["critic_calls"],assembler,static)!=want or critic["status"] not in {"success","contract_error"} or result["sandbox_worker_starts"]!=0:raise RuntimeError("Stage48-50 artifact mismatch")
 if not(state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["stop_reason"] is None and state0["next_required_action"]=="FOURTH_THOMPSON_SELECTION" and state0["selection_count"]==3 and state0["physical_selector_invocation_count_observed"]==3 and state0["discarded_selector_invocation_count"]==0 and state0["active_runtime_consumed_seconds"]==15927.621097299954 and tree0["nodes"][0]["train_heuristic"]==.475 and tree0["nodes"][0]["pull_count"]==3 and len(tree0["nodes"])==1 and len(tree0["mutation_attempts"])==3 and all(usage0["counts"][str(x)]==1 for x in (1000,1002,1006))):raise RuntimeError("Stage50 state mismatch")
 if selector_rng_hash(selector0)!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4":raise RuntimeError("Stage50 RNG mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for result in results0:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**result))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);began=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,3)!=(1.475,4.525) or selection["rng_state_before_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4" or sample["sampled_theta"]!=.16942627903816385 or selection["rng_state_after_hash"]!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("V4 fourth selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for seed,index in ((1000,1),(1002,2),(1006,3)):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v4-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,.25,3,1007) or chosen.evidence_bundle_hash!="8a9a42122101d48a95db6cb8dde0b20504c8f3f353539391baf7ce874380be4e":raise RuntimeError("V4 fourth failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash);all_prior=set(MIDS)
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf","6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):all_prior.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 if mid in all_prior:raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":4,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":4,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"source_line_contract_hash":SOURCE_LINE_CONTRACT_HASH,"assembler_version":ASSEMBLER_VERSION,"assembler_hash":ASSEMBLER_CONFIG_HASH,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"3/6"}
 history.consume_at_mutation_start(chosen,"v4-production-selection-4");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":4,"physical_selector_invocation_count_observed":4,"mutation_starts":4,"pending_selection":False,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};prior.persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("V4 mutation identity mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-began;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","FIFTH_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":4,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";result_log=[{"tree_id":production_tree_id(ROOT),"selection_index":4,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=False,pending_child_evaluation=bool(child),completed_mutations=4,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage51_production_runtime_seconds=runtime);snap,cp=prior.persist(tree,selector,state,[selection],[start],result_log,usage)
 bundle=read(Path(result.artifact_path)/"input/evidence_bundle.json");evidence_map={f"E{i+1}":x["evidence_id"] for i,x in enumerate(bundle["evidence_items"])};report={"preflight":deps.status,"transport_readiness":"PASS","assembler_readiness":"PASS","selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};prior.atomic(OUT/"stage51_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
