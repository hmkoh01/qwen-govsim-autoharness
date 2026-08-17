from __future__ import annotations
import json,sys,time
from dataclasses import asdict,fields
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.tools import run_stage32_v2_fifth_mutation as b
from GO.mutation import MutationResult
from GO.mutation.operator_v2 import MutationPipelineV2
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory,FailureUsageRecord
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *
from GO.search.selection_transaction import DurableSelectionTransaction,prepare_live_mutation_dependencies
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=b.SEARCH;R28=b.R28;PRIOR=SEARCH/"stage32";OUT=SEARCH/"stage33";TX=OUT/"selection_transaction";E=b.E;SOURCE=b.SOURCE;ADMISSION=b.ADMISSION
read=b.read;hh=b.hh;atomic=b.atomic
class MutationBudgetExhaustedError(RuntimeError):pass
def assert_mutation_start_allowed(starts,max_starts=6):
 if starts>=max_starts:raise MutationBudgetExhaustedError("mutation budget exhausted; mutation #7 forbidden")
def terminal_state(result_status,child_exists):
 if result_status=="PIPELINE_ERROR":return "FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 if child_exists:return "READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 return "STOPPED_BUDGET","NONE_SEARCH_TERMINATED","BUDGET_EXHAUSTED"
def report_schema_ready():
 required={"mutation_id","status","critic_calls","refiner_calls","sandbox_worker_starts","artifact_path"};fixture={"result_fields":sorted(required),"selection_index":6,"terminal":["STOPPED_BUDGET","BUDGET_EXHAUSTED","NONE_SEARCH_TERMINATED"]}
 return required.issubset({x.name for x in fields(MutationResult)}) and json.loads(b.b.canonical_json(fixture))==fixture and terminal_state("CRITIC_FAILED",False)==("STOPPED_BUDGET","NONE_SEARCH_TERMINATED","BUDGET_EXHAUSTED") and terminal_state("SUCCESS",True)==("READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None)
def build_report(selection,chosen,key,evidence_map,start,usage,row,attempt,plan,runtime,total,state,snap,cp):
 return {"preflight":"READY","report_schema_readiness":"PASS","selection":selection,"failure":{"seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":row,"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":hh(cp),"persistence_order":["MutationResult","tree.record_mutation_result","selection_completion","current_checkpoint","stage33_report"],"report_recovery_replays_production":False,"mutation_seven_guard":"ENABLED"}
def main():
 if OUT.exists():raise RuntimeError("Stage33 already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:all(callable(x) for x in (atomic,b.b.canonical_json,build_report,terminal_state,assert_mutation_start_allowed)) and report_schema_ready())
 state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");usage0=read(PRIOR/"failure_usage.json");incident=read(R28/"incident_resolution.json");pool=read(E/"failure_pool.json");reference=read(SEARCH/"root_evaluation_reference.json")
 rows=[[json.loads(x) for x in (R28/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()][0],*[read(SEARCH/f"stage{i}/mutation_result.json") for i in (29,30,31,32)]]
 if deps.status!="READY" or not report_schema_ready() or incident["status"]!="RESOLVED" or state0.get("stage31_unmeasured_precommit_compute") is not True or state0["status"]!="READY_FOR_NEXT_SELECTION" or state0["next_required_action"]!="SIXTH_AND_FINAL_THOMPSON_SELECTION" or state0["selection_count"]!=5 or state0["mutation_starts"]!=state0["completed_mutations"] or state0["mutation_starts"]!=5 or tree0["nodes"][0]["pull_count"]!=5 or [x["status"] for x in rows]!=["CRITIC_FAILED"]*5:raise RuntimeError("Stage33 hardened preflight mismatch")
 assert_mutation_start_allowed(state0["mutation_starts"])
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION)
 view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];pipeline=MutationPipelineV2.production();_=(reference["carry_forward_certificate_id"],pipeline.artifact_storage,FailureSelector)
 old={x["mutation_id"] for x in rows}|{json.loads(x)["mutation_id"] for x in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()}
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0)
 for x in rows:tree.record_mutation_result(root.node_id,MutationResult(**{k:x[k] for k in MutationResult.__dataclass_fields__}))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(PRIOR/"selector_state.json"));started=time.perf_counter()
 if thompson_parameters(.475,5)!=(1.475,6.525):raise RuntimeError("posterior mismatch")
 tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if selection["selection_index"]!=6 or sample["sampled_theta"]!=.18383695266272776 or selection["rng_state_before_hash"]!="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e" or selection["rng_state_after_hash"]!="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971":raise RuntimeError("selection #6 sentinel mismatch")
 history=FailureUsageHistory();history.records=[FailureUsageRecord(**x) for x in usage0["entries"]];chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/3,4,1009) or chosen.evidence_bundle_hash!="ce4dae228a450677b14f0a433150845d09e3f09cca22100cdca7dd65a973238a":raise RuntimeError("failure selection #6 mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
 if mid in old:raise RuntimeError("mutation replay/collision")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":6,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":6,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"5/6"};OUT.mkdir(parents=True,exist_ok=True);atomic(OUT/"mutation_start.json",start)
 used=history.consume_at_mutation_start(chosen,"v2-production-selection-6");used_seeds={1000,1002,1006,1007,1008,chosen.seed_id};usage={"entries":[*usage0["entries"],asdict(used)],"counts":{str(x.seed_id):(1 if x.seed_id in used_seeds else 0) for x in failures},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};atomic(OUT/"failure_usage.json",usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
 row={"tree_id":production_tree_id(ROOT),"selection_index":6,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()};atomic(OUT/"mutation_result.json",row)
 attempt=tree.record_mutation_result(root.node_id,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None;status,next_action,stop=terminal_state(result.status,bool(child));tx.complete_pending({"selection_index":6,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status})
 state={**state0,"status":status,"next_required_action":next_action,"stop_reason":stop,"selection_count":6,"physical_selector_invocation_count_observed":8,"historical_discarded_selector_invocations":2,"mutation_starts":6,"completed_mutations":6,"pending_selection":False,"pending_mutation":False,"pending_recovery":result.status=="PIPELINE_ERROR","pending_child_evaluation":bool(child),"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":172800-total,"last_mutation_id":mid,"last_mutation_status":result.status,"stage33_production_runtime_seconds":runtime,"mutation_seven_allowed":False,"child_evaluation_allowed":bool(child)}
 snap=tree.snapshot();atomic(OUT/"tree_snapshot.json",snap);atomic(OUT/"selector_state.json",selector.checkpoint());atomic(OUT/"orchestrator_state.json",state);cp={"tree_state_hash":hh(snap),"selector_state_hash":hh(selector.checkpoint()),"orchestrator_state_hash":hh(state),"mutation_start_hash":hh(start),"mutation_result_hash":hh(row),"failure_usage_hash":hh(usage)};atomic(OUT/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":33,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":hh(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]})
 evidence_map=read(Path(result.artifact_path)/"critic/generation/evidence_reference_map.json") if result.critic_calls else {};report=build_report(selection,chosen,key,evidence_map,start,usage,row,attempt,plan,runtime,total,state,snap,cp);atomic(OUT/"stage33_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
