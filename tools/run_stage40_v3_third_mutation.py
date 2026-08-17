from __future__ import annotations
import json,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
import GO.tools.run_stage39_v3_second_mutation as base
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

SEARCH=base.SEARCH;PRIOR=SEARCH/"stage39";OUT=SEARCH/"stage40";TX=OUT/"selection_transaction";E=base.E;SOURCE=base.SOURCE;ADMISSION=base.ADMISSION
base.OUT=OUT
def main():
 if OUT.exists():raise RuntimeError("Stage40 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v3(ROOT);verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");selector0=read(PRIOR/"selector_state.json");usage0=read(PRIOR/"failure_usage.json");pool=read(E/"failure_pool.json")
 result_paths=(ROOT/"GO/pm/499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d/mutation_result.json",ROOT/"GO/pm/26b3909092a68501b144b87e64f59f516a66a89fef0cd6ce7ba5b3b8c66625c5/mutation_result.json");prior_results=[read(x) for x in result_paths]
 if not(state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["selection_count"]==2 and state0["physical_selector_invocation_count_observed"]==2 and tree0["nodes"][0]["pull_count"]==2 and len(tree0["mutation_attempts"])==2 and all(x["status"]=="STATIC_VALIDATION_FAILED" for x in prior_results) and usage0["counts"]["1000"]==usage0["counts"]["1002"]==1 and selector_rng_hash(selector0)=="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128"):raise RuntimeError("Stage39 integrity mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for value in prior_results:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**value))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);started=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,2)!=(1.475,3.525) or sample["sampled_theta"]!=0.3640035867371598 or selection["rng_state_before_hash"]!="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128" or selection["rng_state_after_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("Stage40 selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for index,seed in enumerate((1000,1002),1):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v3-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,1/6,2,1006) or chosen.evidence_bundle_hash!="1c6948c164ed6c79fb986c4cf33ed8cbe4f726bed581c830a3fe87f7f628ea6e":raise RuntimeError("Stage40 failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(ROOT_VERIFIER_ID,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash);prior={x["mutation_id"] for x in prior_results}
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):prior.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 if mid in prior:raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":3,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":3,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"2/6"};history.consume_at_mutation_start(chosen,"v3-production-selection-3");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":3,"physical_selector_invocation_count_observed":3,"mutation_starts":3,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};base.persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation ID mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","FOURTH_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":3,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";results=[{"tree_id":production_tree_id(ROOT),"selection_index":3,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=False,pending_child_evaluation=bool(child),completed_mutations=3,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage40_production_runtime_seconds=runtime);snap,cp=base.persist(tree,selector,state,[selection],[start],results,usage);report={"preflight":deps.status,"selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};base.atomic(OUT/"stage40_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
