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
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH=ROOT/"GO/outputs/production_search"/SEARCH_DIR_NAME;R28=SEARCH/"runtime";PRIOR=SEARCH/"stage29";OUT=SEARCH/"stage30";TX=OUT/"selection_transaction";E=ROOT/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e";SOURCE=ROOT/"GO/verifiers/root/verifier.py";ADMISSION=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def hh(v):import hashlib;return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def atomic(path,value):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(value if isinstance(value,str) else canonical_json(value),encoding="utf-8");os.replace(tmp,path)
def main():
 if OUT.exists():raise RuntimeError("Stage30 already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:all(callable(x) for x in (atomic,canonical_json)))
 state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");usage0=read(PRIOR/"failure_usage.json");r1=[json.loads(x) for x in (R28/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()][0];r2=read(PRIOR/"mutation_result.json");incident=read(R28/"incident_resolution.json");pool=read(E/"failure_pool.json");reference=read(SEARCH/"root_evaluation_reference.json")
 if deps.status!="READY" or incident["status"]!="RESOLVED" or state0["status"]!="READY_FOR_NEXT_SELECTION" or state0["next_required_action"]!="THIRD_THOMPSON_SELECTION" or state0["selection_count"]!=state0["mutation_starts"] or state0["mutation_starts"]!=2 or tree0["nodes"][0]["pull_count"]!=2 or [r1["status"],r2["status"]]!=["CRITIC_FAILED","CRITIC_FAILED"]:raise RuntimeError("Stage30 hardened preflight mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID);failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];pipeline=MutationPipelineV2.production();all_old={r1["mutation_id"],r2["mutation_id"]}|{json.loads(x)["mutation_id"] for x in (ROOT/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutation_results.jsonl").read_text(encoding="utf-8").splitlines()};_=(reference["carry_forward_certificate_id"],pipeline.artifact_storage,FailureSelector)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0);tree.record_mutation_result(root.node_id,MutationResult(**{k:r1[k] for k in MutationResult.__dataclass_fields__}));tree.record_mutation_result(root.node_id,MutationResult(**{k:r2[k] for k in MutationResult.__dataclass_fields__}))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(read(PRIOR/"selector_state.json"));started=time.perf_counter()
 if thompson_parameters(.475,2)!=(1.475,3.525):raise RuntimeError("posterior mismatch")
 tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if selection["selection_index"]!=3 or sample["sampled_theta"]!=.3640035867371598 or selection["rng_state_before_hash"]!="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128" or selection["rng_state_after_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4":raise RuntimeError("selection #3 sentinel mismatch")
 history=FailureUsageHistory();history.records=[FailureUsageRecord(**x) for x in usage0["entries"]];chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/6,2,1006) or chosen.evidence_bundle_hash!="1c6948c164ed6c79fb986c4cf33ed8cbe4f726bed581c830a3fe87f7f628ea6e":raise RuntimeError("failure selection #3 mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);mid=pipeline._stable_mutation_id(parent.verifier_id,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash)
 if mid in all_old:raise RuntimeError("mutation replay/collision")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":3,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":3,"parent_verifier_id":parent.verifier_id,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"2/6"};OUT.mkdir(parents=True,exist_ok=True);atomic(OUT/"mutation_start.json",start);used=history.consume_at_mutation_start(chosen,"v2-production-selection-3");usage={"entries":[*usage0["entries"],asdict(used)],"counts":{str(s):(1 if s in (1000,1002,chosen.seed_id) else 0) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};atomic(OUT/"failure_usage.json",usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation identity mismatch")
 attempt=tree.record_mutation_result(root.node_id,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","FOURTH_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":3,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});state={**state0,"status":status,"next_required_action":next_action,"stop_reason":stop,"selection_count":3,"physical_selector_invocation_count_observed":5,"historical_discarded_selector_invocations":2,"mutation_starts":3,"completed_mutations":3,"pending_selection":False,"pending_mutation":False,"pending_child_evaluation":bool(child),"active_runtime_consumed_seconds":total,"remaining_active_runtime_seconds":172800-total,"last_mutation_id":mid,"last_mutation_status":result.status,"stage30_production_runtime_seconds":runtime};snap=tree.snapshot();row={"tree_id":production_tree_id(ROOT),"selection_index":3,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()};atomic(OUT/"tree_snapshot.json",snap);atomic(OUT/"selector_state.json",selector.checkpoint());atomic(OUT/"orchestrator_state.json",state);atomic(OUT/"mutation_result.json",row);cp={"tree_state_hash":hh(snap),"selector_state_hash":hh(selector.checkpoint()),"orchestrator_state_hash":hh(state),"mutation_start_hash":hh(start),"mutation_result_hash":hh(row),"failure_usage_hash":hh(usage)};atomic(OUT/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":30,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":hh(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]});report={"preflight":"READY","selection":selection,"failure":{"seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":hh(cp)};atomic(OUT/"stage30_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
