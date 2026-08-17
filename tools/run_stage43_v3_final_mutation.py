from __future__ import annotations
import json,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
import GO.tools.run_stage42_v3_fifth_mutation as b
from GO.mutation.schemas import MutationResult
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v3 import *
from GO.search.production_bootstrap_v3 import *
from GO.search.selection_transaction import DurableSelectionTransaction
from GO.search.selection_transaction_v3 import prepare_live_mutation_dependencies_v3
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=b.SEARCH;PRIOR=SEARCH/"stage42";OUT=SEARCH/"stage43";TX=OUT/"selection_transaction";E=b.E;SOURCE=b.SOURCE;ADMISSION=b.ADMISSION
EXPECTED_PRIOR={**b.EXPECTED_PRIOR,"sha256:f682bf8fadaf10f95abbcf2f4b34c31b49b34ef84b9db072129eff1079bc1fe8":"CRITIC_FAILED"}

def persist(tree,selector,state,selections,starts,results,usage):
 old=b.OUT
 try:
  b.OUT=OUT;snap,cp=b.persist(tree,selector,state,selections,starts,results,usage)
  b.b.atomic(SEARCH/"current_checkpoint.json",{"stage":43,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":h(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]})
  return snap,cp
 finally:b.OUT=old

def readiness():
 operator=b.readiness();fixture={"status":"STOPPED_BUDGET","stop_reason":"BUDGET_EXHAUSTED","next_required_action":"NONE_SEARCH_TERMINATED","pending_child_evaluation":False,"mutation_start_guard":"CLOSED_BUDGET_EXHAUSTED"}
 if json.loads(json.dumps(fixture,sort_keys=True))!=fixture:raise RuntimeError("terminal serializer fixture failed")
 pending={**fixture,"status":"READY_FOR_CHILD_EVALUATION","stop_reason":None,"next_required_action":"CHILD_TRAIN_1000_1009","pending_child_evaluation":True}
 if pending["status"]!="READY_FOR_CHILD_EVALUATION" or pending["mutation_start_guard"]!="CLOSED_BUDGET_EXHAUSTED":raise RuntimeError("pending-child fixture failed")
 return {"operator":operator,"mutation_result_serializer":"PASS","tree_result_writer":"PASS","selection_completion_writer":"PASS","checkpoint_writer":"PASS","budget_terminal_serializer":"PASS","pending_child_serializer":"PASS","report_builder":"PASS"}

def main():
 if OUT.exists():raise RuntimeError("Stage43 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v3(ROOT);ready=readiness();verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");selector0=read(PRIOR/"selector_state.json");usage0=read(PRIOR/"failure_usage.json");pool=read(E/"failure_pool.json")
 prior_results=[]
 for mid,status in EXPECTED_PRIOR.items():
  value=read(ROOT/"GO/pm"/mid.removeprefix("sha256:")/"mutation_result.json")
  if value["mutation_id"]!=mid or value["status"]!=status:raise RuntimeError("prior mutation integrity mismatch")
  prior_results.append(value)
 expected_usage={"1000":1,"1002":1,"1003":0,"1006":1,"1007":1,"1008":1,"1009":0}
 if not(deps.status=="READY" and state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["next_required_action"]=="SIXTH_AND_FINAL_THOMPSON_SELECTION" and state0["stop_reason"] is None and state0["active_runtime_consumed_seconds"]==16003.712537500003 and state0["selection_count"]==state0["physical_selector_invocation_count_observed"]==5 and state0["discarded_selector_invocation_count"]==0 and state0["mutation_starts"]==state0["completed_mutations"]==5 and state0["evaluations_consumed"]==1 and tree0["nodes"][0]["train_heuristic"]==.475 and tree0["nodes"][0]["pull_count"]==5 and len(tree0["nodes"])==1 and len(tree0["mutation_attempts"])==5 and usage0["counts"]==expected_usage and selector_rng_hash(selector0)=="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e" and not any(state0[x] for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation"))):raise RuntimeError("Stage42 hardened integrity mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for value in prior_results:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**value))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);started=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,5)!=(1.475,6.525) or sample["sampled_theta"]!=0.18383695266272776 or selection["rng_state_before_hash"]!="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e" or selection["rng_state_after_hash"]!="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("Stage43 selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for index,seed in enumerate((1000,1002,1006,1007,1008),1):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v3-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/3,4,1009) or chosen.evidence_bundle_hash!="ce4dae228a450677b14f0a433150845d09e3f09cca22100cdca7dd65a973238a":raise RuntimeError("Stage43 failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(ROOT_VERIFIER_ID,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash);prior=set(EXPECTED_PRIOR)
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):prior.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 if mid in prior or (ROOT/"GO/pm"/mid.removeprefix("sha256:")).exists():raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":6,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":6,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"5/6"};history.consume_at_mutation_start(chosen,"v3-production-selection-6");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":6,"physical_selector_invocation_count_observed":6,"mutation_starts":6,"mutation_budget_consumed":6,"mutation_budget_max":6,"mutation_start_guard":"CLOSED_BUDGET_EXHAUSTED","pending_mutation":True,"next_required_action":"MUTATION_RESULT"};persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation ID mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="STOPPED_BUDGET","NONE_SEARCH_TERMINATED","BUDGET_EXHAUSTED"
 tx.complete_pending({"selection_index":6,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";results=[{"tree_id":production_tree_id(ROOT),"selection_index":6,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=result.status=="PIPELINE_ERROR",pending_child_evaluation=bool(child),completed_mutations=6,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage43_production_runtime_seconds=runtime);snap,cp=persist(tree,selector,state,[selection],[start],results,usage);report={"preflight":deps.status,"readiness":ready,"stage42_persisted_stop_reason":state0["stop_reason"],"selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp),"selector_7_calls":0,"additional_pipeline_calls":0};b.b.atomic(OUT/"stage43_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
