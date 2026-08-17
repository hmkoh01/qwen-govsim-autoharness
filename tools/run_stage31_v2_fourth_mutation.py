from __future__ import annotations

import json, sys, time
from dataclasses import asdict
from pathlib import Path

_ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(_ROOT),str(_ROOT/"govsim")]
from GO.tools import run_stage30_v2_third_mutation as b
from GO.mutation import MutationResult
from GO.mutation.operator_v2 import MutationPipelineV2
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure, FailureSelector, FailureUsageHistory, FailureUsageRecord
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter, ProductionEvaluationAdapter, ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *
from GO.search.selection_transaction import DurableSelectionTransaction, prepare_live_mutation_dependencies
from GO.search.thompson import ThompsonNodeSelector, thompson_parameters
from GO.search.tree import HypothesisTree

ROOT=b.ROOT; SEARCH=b.SEARCH; R28=b.R28; PRIOR=SEARCH/"stage30"; OUT=SEARCH/"stage31"; TX=OUT/"selection_transaction"
E=b.E; SOURCE=b.SOURCE; ADMISSION=b.ADMISSION
read=b.read; hh=b.hh; atomic=b.atomic

def main():
    resuming=OUT.exists()
    if resuming and not (TX/"pending_selection.json").exists(): raise RuntimeError("Stage31 conflicting/replayed state")
    deps=prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:all(callable(x) for x in (atomic,b.canonical_json)))
    state0=read(PRIOR/"orchestrator_state.json"); tree0=read(PRIOR/"tree_snapshot.json"); usage0=read(PRIOR/"failure_usage.json")
    r1=[json.loads(x) for x in (R28/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()][0]
    r2=read(SEARCH/"stage29/mutation_result.json"); r3=read(PRIOR/"mutation_result.json")
    incident=read(R28/"incident_resolution.json"); pool=read(E/"failure_pool.json"); reference=read(SEARCH/"root_evaluation_reference.json")
    if (deps.status!="READY" or incident["status"]!="RESOLVED" or state0["status"]!="READY_FOR_NEXT_SELECTION"
        or state0["next_required_action"]!="FOURTH_THOMPSON_SELECTION" or state0["selection_count"]!=3
        or state0["mutation_starts"]!=state0["completed_mutations"] or state0["mutation_starts"]!=3
        or tree0["nodes"][0]["pull_count"]!=3 or [r1["status"],r2["status"],r3["status"]]!=["CRITIC_FAILED"]*3):
        raise RuntimeError("Stage31 hardened preflight mismatch")
    parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION)
    view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
    failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]]
    pipeline=MutationPipelineV2.production(); _=(reference["carry_forward_certificate_id"],pipeline.artifact_storage,FailureSelector)
    old={r1["mutation_id"],r2["mutation_id"],r3["mutation_id"]}|{json.loads(x)["mutation_id"] for x in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()}
    tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH); root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE)); tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0)
    for row in (r1,r2,r3): tree.record_mutation_result(root.node_id,MutationResult(**{k:row[k] for k in MutationResult.__dataclass_fields__}))
    selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0); selector.restore(read(TX/"selector_state.json") if resuming else read(PRIOR/"selector_state.json")); started=time.perf_counter()
    if thompson_parameters(.475,3)!=(1.475,4.525): raise RuntimeError("posterior mismatch")
    tx=DurableSelectionTransaction(TX); selection=read(TX/"pending_selection.json") if resuming else tx.select_and_commit(selector,tree); sample=selection["per_node"][0]
    if (selection["selection_index"]!=4 or sample["sampled_theta"]!=.16942627903816385
        or selection["rng_state_before_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4"
        or selection["rng_state_after_hash"]!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d"):
        raise RuntimeError("selection #4 sentinel mismatch")
    history=FailureUsageHistory(); history.records=[FailureUsageRecord(**x) for x in usage0["entries"]]
    chosen=FailureSelector().select(parent.verifier_id,.475,failures,history); key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
    if key!=(0,.25,3,1007) or chosen.evidence_bundle_hash!="8a9a42122101d48a95db6cb8dde0b20504c8f3f353539391baf7ce874380be4e": raise RuntimeError("failure selection #4 mismatch")
    mi=ProductionMutationInputAdapter().build(parent,view,chosen); mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
    if mid in old: raise RuntimeError("mutation replay/collision")
    plan=pipeline.artifact_storage.preflight(mid)
    start={"sequence":4,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":4,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"3/6"}
    OUT.mkdir(parents=True,exist_ok=True)
    if resuming:
        if read(OUT/"mutation_start.json")!=start: raise RuntimeError("Stage31 mutation-start integrity mismatch")
    else: atomic(OUT/"mutation_start.json",start)
    used=history.consume_at_mutation_start(chosen,"v2-production-selection-4")
    usage={"entries":[*usage0["entries"],asdict(used)],"counts":{str(s):(1 if s in (1000,1002,1006,chosen.seed_id) else 0) for s in b.ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH}; atomic(OUT/"failure_usage.json",usage)
    result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
    if result.mutation_id!=mid: raise RuntimeError("mutation identity mismatch")
    attempt=tree.record_mutation_result(root.node_id,result); runtime=time.perf_counter()-started; total=state0["active_runtime_consumed_seconds"]+runtime; child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
    if result.status=="PIPELINE_ERROR": status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
    elif child: status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
    else: status,next_action,stop="READY_FOR_NEXT_SELECTION","FIFTH_THOMPSON_SELECTION",None
    tx.complete_pending({"selection_index":4,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status})
    state={**state0,"status":status,"next_required_action":next_action,"stop_reason":stop,"selection_count":4,"physical_selector_invocation_count_observed":6,"historical_discarded_selector_invocations":2,"mutation_starts":4,"completed_mutations":4,"pending_selection":False,"pending_mutation":False,"pending_child_evaluation":bool(child),"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":172800-total,"last_mutation_id":mid,"last_mutation_status":result.status,"stage31_production_runtime_seconds":runtime,"stage31_resumed_persisted_selection":resuming,"stage31_unmeasured_precommit_compute":resuming}
    snap=tree.snapshot(); row={"tree_id":production_tree_id(ROOT),"selection_index":4,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}
    atomic(OUT/"tree_snapshot.json",snap); atomic(OUT/"selector_state.json",selector.checkpoint()); atomic(OUT/"orchestrator_state.json",state); atomic(OUT/"mutation_result.json",row)
    cp={"tree_state_hash":hh(snap),"selector_state_hash":hh(selector.checkpoint()),"orchestrator_state_hash":hh(state),"mutation_start_hash":hh(start),"mutation_result_hash":hh(row),"failure_usage_hash":hh(usage)}; atomic(OUT/"checkpoint.json",cp)
    atomic(SEARCH/"current_checkpoint.json",{"stage":31,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":hh(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]})
    evidence_map=read(Path(result.artifact_path)/"critic/generation/evidence_reference_map.json")
    report={"preflight":"READY","selection":selection,"failure":{"seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash,"evidence_map":evidence_map},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":hh(cp)}; atomic(OUT/"stage31_report.json",report); print(json.dumps(report,ensure_ascii=False,indent=2))
    if result.status=="PIPELINE_ERROR": raise SystemExit(2)

if __name__=="__main__": main()
