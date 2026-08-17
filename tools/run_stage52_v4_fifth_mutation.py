from __future__ import annotations
import json,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
import GO.tools.run_stage50_v4_third_mutation as shared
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
SEARCH=ROOT/"GO/outputs/production_search"/production_tree_id(ROOT).removeprefix("sha256:");PREVIOUS=SEARCH/"stage51";OUT=SEARCH/"stage52";TX=OUT/"selection_transaction";shared.OUT=OUT
E=shared.E;SOURCE=shared.SOURCE;ADMISSION=shared.ADMISSION
MIDS=shared.MIDS+("sha256:d2006789d35f51be9f8e4f540bbc77abbd3b0ede58db50053fc3fab88202a907","sha256:12aef87bb80c3354cb9c2be10ae961d66757dbb66b24817fef9ae2a2eeec2d74")
def main():
 if OUT.exists():raise RuntimeError("Stage52 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v4(ROOT);verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PREVIOUS/"orchestrator_state.json");tree0=read(PREVIOUS/"tree_snapshot.json");selector0=read(PREVIOUS/"selector_state.json");usage0=read(PREVIOUS/"failure_usage.json");pool=read(E/"failure_pool.json");results0=[read(ROOT/"GO/pm"/x.removeprefix("sha256:")/"mutation_result.json") for x in MIDS]
 expected=("STATIC_VALIDATION_FAILED","STATIC_VALIDATION_FAILED","CRITIC_FAILED","CRITIC_FAILED")
 for index,(mid,result,status) in enumerate(zip(MIDS,results0,expected)):
  base=ROOT/"GO/pm"/mid.removeprefix("sha256:");critic=read(base/"critic/generation/metadata.json");assembler=(base/"refiner/generation/assembly.json").exists();static=(base/"validation/static_validation.json").exists()
  if result["status"]!=status or result["critic_calls"]!=1 or result["sandbox_worker_starts"]!=0 or assembler!=(index<2) or static!=(index<2) or critic["status"] not in {"success","contract_error"}:raise RuntimeError("Stage48-51 artifact mismatch")
 incident={"physical_selector_calls":0,"failure_selector_calls":0,"mutation_pipeline_calls":0,"critic_calls":0,"refiner_calls":0,"assembler_calls":0,"static_calls":0,"sandbox_calls":0,"scientific_artifacts":0,"classification":"PREFLIGHT_ONLY_NOT_SCIENTIFIC"}
 if not(state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["stop_reason"] is None and state0["next_required_action"]=="FIFTH_THOMPSON_SELECTION" and state0["selection_count"]==4 and state0["physical_selector_invocation_count_observed"]==4 and state0["discarded_selector_invocation_count"]==0 and state0["active_runtime_consumed_seconds"]==15961.428300699961 and tree0["nodes"][0]["train_heuristic"]==.475 and tree0["nodes"][0]["pull_count"]==4 and len(tree0["nodes"])==1 and len(tree0["mutation_attempts"])==4 and all(usage0["counts"][str(x)]==1 for x in (1000,1002,1006,1007))):raise RuntimeError("Stage51 state mismatch")
 if selector_rng_hash(selector0)!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d":raise RuntimeError("Stage51 RNG mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for result in results0:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**result))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);began=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,4)!=(1.475,5.525) or selection["rng_state_before_hash"]!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d" or sample["sampled_theta"]!=.49273351713663044 or selection["rng_state_after_hash"]!="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("V4 fifth selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for seed,index in ((1000,1),(1002,2),(1006,3),(1007,4)):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v4-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,.25,3,1008) or chosen.evidence_bundle_hash!="807ccd8d8dc6f17e7eaa5c8a0de66c9bd4b0e51dc50e53fe65229300843d0128":raise RuntimeError("V4 fifth failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash);all_prior=set(MIDS)
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf","6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):all_prior.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 if mid in all_prior:raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":5,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":5,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"source_line_contract_hash":SOURCE_LINE_CONTRACT_HASH,"assembler_version":ASSEMBLER_VERSION,"assembler_hash":ASSEMBLER_CONFIG_HASH,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"4/6"}
 history.consume_at_mutation_start(chosen,"v4-production-selection-5");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":5,"physical_selector_invocation_count_observed":5,"mutation_starts":5,"pending_selection":False,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};shared.persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("V4 mutation identity mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-began;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","SIXTH_AND_FINAL_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":5,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";result_log=[{"tree_id":production_tree_id(ROOT),"selection_index":5,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=False,pending_child_evaluation=bool(child),completed_mutations=5,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage52_production_runtime_seconds=runtime);snap,cp=shared.persist(tree,selector,state,[selection],[start],result_log,usage)
 bundle=read(Path(result.artifact_path)/"input/evidence_bundle.json");evidence_map={f"E{i+1}":x["evidence_id"] for i,x in enumerate(bundle["evidence_items"])};report={"preflight":deps.status,"transport_readiness":"PASS","assembler_readiness":"PASS","stage51_preflight_only_incident":incident,"selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};shared.atomic(OUT/"stage52_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
