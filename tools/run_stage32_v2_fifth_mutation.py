from __future__ import annotations
import json,sys,time
from dataclasses import asdict,fields
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.tools import run_stage31_v2_fourth_mutation as b
from GO.mutation import MutationResult
from GO.mutation.operator_v2 import MutationPipelineV2
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure,FailureSelector,FailureUsageHistory,FailureUsageRecord
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *
from GO.search.selection_transaction import DurableSelectionTransaction,prepare_live_mutation_dependencies
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=b.SEARCH;R28=b.R28;PRIOR=SEARCH/"stage31";OUT=SEARCH/"stage32";TX=OUT/"selection_transaction";E=b.E;SOURCE=b.SOURCE;ADMISSION=b.ADMISSION
read=b.read;hh=b.hh;atomic=b.atomic

def report_schema_ready():
    required={"mutation_id","status","critic_calls","refiner_calls","sandbox_worker_starts","artifact_path"}
    if not required.issubset({x.name for x in fields(MutationResult)}): return False
    fixture={"result_fields":sorted(required),"selection_index":5,"path_threshold":240}
    return json.loads(b.canonical_json(fixture))==fixture

def build_report(selection,chosen,key,evidence_map,start,usage,row,attempt,plan,runtime,total,state,snap,cp):
    return {"preflight":"READY","report_schema_readiness":"PASS","selection":selection,"failure":{"seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":row,"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":hh(cp),"persistence_order":["MutationResult","tree.record_mutation_result","selection_completion","current_checkpoint","stage32_report"],"report_recovery_replays_production":False}

def main():
    if OUT.exists(): raise RuntimeError("Stage32 already exists; replay forbidden")
    deps=prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:all(callable(x) for x in (atomic,b.canonical_json,build_report)) and report_schema_ready())
    state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");usage0=read(PRIOR/"failure_usage.json");incident=read(R28/"incident_resolution.json");pool=read(E/"failure_pool.json");reference=read(SEARCH/"root_evaluation_reference.json")
    rows=[[json.loads(x) for x in (R28/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()][0],read(SEARCH/"stage29/mutation_result.json"),read(SEARCH/"stage30/mutation_result.json"),read(PRIOR/"mutation_result.json")]
    if deps.status!="READY" or not report_schema_ready() or incident["status"]!="RESOLVED" or state0.get("stage31_unmeasured_precommit_compute") is not True or state0["status"]!="READY_FOR_NEXT_SELECTION" or state0["next_required_action"]!="FIFTH_THOMPSON_SELECTION" or state0["selection_count"]!=4 or state0["mutation_starts"]!=state0["completed_mutations"] or state0["mutation_starts"]!=4 or tree0["nodes"][0]["pull_count"]!=4 or [x["status"] for x in rows]!=["CRITIC_FAILED"]*4:raise RuntimeError("Stage32 hardened preflight mismatch")
    parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION)
    view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];pipeline=MutationPipelineV2.production();_=(reference["carry_forward_certificate_id"],pipeline.artifact_storage,FailureSelector)
    old={x["mutation_id"] for x in rows}|{json.loads(x)["mutation_id"] for x in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()}
    tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0)
    for x in rows:tree.record_mutation_result(root.node_id,MutationResult(**{k:x[k] for k in MutationResult.__dataclass_fields__}))
    selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(PRIOR/"selector_state.json"));started=time.perf_counter()
    if thompson_parameters(.475,4)!=(1.475,5.525):raise RuntimeError("posterior mismatch")
    tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
    if selection["selection_index"]!=5 or sample["sampled_theta"]!=.49273351713663044 or selection["rng_state_before_hash"]!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d" or selection["rng_state_after_hash"]!="25565d99fe408a21ccd39276f70a0e10c7636cd6e93e083460efeae375c07c2e":raise RuntimeError("selection #5 sentinel mismatch")
    history=FailureUsageHistory();history.records=[FailureUsageRecord(**x) for x in usage0["entries"]];chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
    if key!=(0,.25,3,1008) or chosen.evidence_bundle_hash!="807ccd8d8dc6f17e7eaa5c8a0de66c9bd4b0e51dc50e53fe65229300843d0128":raise RuntimeError("failure selection #5 mismatch")
    mi=ProductionMutationInputAdapter().build(parent,view,chosen);mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
    if mid in old:raise RuntimeError("mutation replay/collision")
    plan=pipeline.artifact_storage.preflight(mid);start={"sequence":5,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":5,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"4/6"};OUT.mkdir(parents=True,exist_ok=True);atomic(OUT/"mutation_start.json",start)
    used=history.consume_at_mutation_start(chosen,"v2-production-selection-5");usage={"entries":[*usage0["entries"],asdict(used)],"counts":{str(s):(1 if s in (1000,1002,1006,1007,chosen.seed_id) else 0) for s in b.b.ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};atomic(OUT/"failure_usage.json",usage)
    result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
    if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
    row={"tree_id":production_tree_id(ROOT),"selection_index":5,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()};atomic(OUT/"mutation_result.json",row)
    attempt=tree.record_mutation_result(root.node_id,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
    if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
    elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
    else:status,next_action,stop="READY_FOR_NEXT_SELECTION","SIXTH_AND_FINAL_THOMPSON_SELECTION",None
    tx.complete_pending({"selection_index":5,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status})
    state={**state0,"status":status,"next_required_action":next_action,"stop_reason":stop,"selection_count":5,"physical_selector_invocation_count_observed":7,"historical_discarded_selector_invocations":2,"mutation_starts":5,"completed_mutations":5,"pending_selection":False,"pending_mutation":False,"pending_child_evaluation":bool(child),"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":172800-total,"last_mutation_id":mid,"last_mutation_status":result.status,"stage32_production_runtime_seconds":runtime}
    snap=tree.snapshot();atomic(OUT/"tree_snapshot.json",snap);atomic(OUT/"selector_state.json",selector.checkpoint());atomic(OUT/"orchestrator_state.json",state)
    cp={"tree_state_hash":hh(snap),"selector_state_hash":hh(selector.checkpoint()),"orchestrator_state_hash":hh(state),"mutation_start_hash":hh(start),"mutation_result_hash":hh(row),"failure_usage_hash":hh(usage)};atomic(OUT/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":32,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":hh(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]})
    evidence_map=read(Path(result.artifact_path)/"critic/generation/evidence_reference_map.json") if result.critic_calls else {};report=build_report(selection,chosen,key,evidence_map,start,usage,row,attempt,plan,runtime,total,state,snap,cp);atomic(OUT/"stage32_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
    if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
