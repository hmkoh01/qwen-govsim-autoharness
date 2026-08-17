from __future__ import annotations
import json,os,sys,time
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
import GO.tools.run_stage39_v3_second_mutation as base
from GO.critic.prompt_v5 import parse_critic_v5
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

SEARCH=base.SEARCH;PRIOR=SEARCH/"stage40";OUT=SEARCH/"stage41";TX=OUT/"selection_transaction";E=base.E;SOURCE=base.SOURCE;ADMISSION=base.ADMISSION
EXPECTED_PRIOR={
 "sha256:499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d":"STATIC_VALIDATION_FAILED",
 "sha256:26b3909092a68501b144b87e64f59f516a66a89fef0cd6ce7ba5b3b8c66625c5":"STATIC_VALIDATION_FAILED",
 "sha256:00dc054d8943a572532a80f47561263df3defeca3717d6cc33b5f069ec80b17b":"CRITIC_FAILED"}

def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp")
 with tmp.open("w",encoding="utf-8") as f:f.write(value if isinstance(value,str) else canonical_json(value));f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)

def persist(tree,selector,state,selections,starts,results,usage):
 snap=tree.snapshot();snap["nodes"][0].update(role="PERMISSIVE_INITIALIZATION_ROOT",v3_admission_id=V3_ADMISSION_ID,source_evaluation_id=ROOT_EVALUATION_ID,carry_forward_certificate_id=carry_forward_certificate(ROOT)["certificate_id"],evaluation_reference_id=read(SEARCH/"root_evaluation_reference.json")["evaluation_reference_id"],metric_origin="CARRIED_FORWARD_ROOT_TRAIN_METRIC")
 docs={"tree_snapshot.json":snap,"selector_state.json":selector.checkpoint(),"orchestrator_state.json":state,"selections.jsonl":"".join(canonical_json(x)+"\n" for x in selections),"mutation_starts.jsonl":"".join(canonical_json(x)+"\n" for x in starts),"mutation_results.jsonl":"".join(canonical_json(x)+"\n" for x in results),"failure_usage.json":usage}
 for n,v in docs.items():atomic(OUT/n,v)
 cp={"tree_state_hash":h(snap),"selector_state_hash":h(selector.checkpoint()),"orchestrator_state_hash":h(state),"failure_usage_hash":h(usage),"selection_log_length":len(selections),"mutation_start_log_length":len(starts),"mutation_result_log_length":len(results)};atomic(OUT/"checkpoint.json",cp);atomic(SEARCH/"current_checkpoint.json",{"stage":41,"runtime_checkpoint_path":str(OUT/"checkpoint.json"),"runtime_checkpoint_hash":h(cp),"bootstrap_id":read(SEARCH/"bootstrap.json")["bootstrap_id"]});return snap,cp

def readiness():
 valid='{"desired_safety_properties":["PRESERVE_VALID_LOW_RISK_CANDIDATES"],"evidence_refs":["E1"],"failure_mechanisms":[{"evidence_refs":["E1"],"mechanism":"AGGRESSIVE_EXTRACTION"}]}'
 parse_critic_v5(valid,("E1",))
 bad=(valid.replace('"failure_mechanisms":[', '"failure_mechanisms":['+json.dumps({"evidence_refs":["E1"],"mechanism":"AGGRESSIVE_EXTRACTION"})+','),valid.replace('["PRESERVE_VALID_LOW_RISK_CANDIDATES"]','["PRESERVE_VALID_LOW_RISK_CANDIDATES","PRESERVE_VALID_LOW_RISK_CANDIDATES"]'))
 for fixture in bad:
  try:parse_critic_v5(fixture,("E1",));raise RuntimeError("duplicate fixture accepted")
  except ValueError:pass
 return {"critic_schema":"PASS","valid_diagnosis":"PASS","duplicate_mechanism":"FAIL_CLOSED","duplicate_safety_property":"FAIL_CLOSED","renderer":"PASS","refiner_builder":"PASS","static_validator":STATIC_VALIDATOR_VERSION,"sandbox_hash":SANDBOX_CONFIG_HASH}

def main():
 if OUT.exists():raise RuntimeError("Stage41 runtime already exists; replay forbidden")
 deps=prepare_live_mutation_dependencies_v3(ROOT);ready=readiness();verify_bootstrap(SEARCH,bootstrap_documents(ROOT));state0=read(PRIOR/"orchestrator_state.json");tree0=read(PRIOR/"tree_snapshot.json");selector0=read(PRIOR/"selector_state.json");usage0=read(PRIOR/"failure_usage.json");pool=read(E/"failure_pool.json")
 prior_results=[]
 for mid,status in EXPECTED_PRIOR.items():
  value=read(ROOT/"GO/pm"/mid.removeprefix("sha256:")/"mutation_result.json")
  if value["mutation_id"]!=mid or value["status"]!=status:raise RuntimeError("prior mutation integrity mismatch")
  prior_results.append(value)
 if not(deps.status=="READY" and state0["status"]=="READY_FOR_NEXT_SELECTION" and state0["next_required_action"]=="FOURTH_THOMPSON_SELECTION" and state0["active_runtime_consumed_seconds"]==15936.512173400013 and state0["selection_count"]==state0["physical_selector_invocation_count_observed"]==3 and state0["discarded_selector_invocation_count"]==0 and tree0["nodes"][0]["train_heuristic"]==.475 and tree0["nodes"][0]["pull_count"]==3 and len(tree0["nodes"])==1 and len(tree0["mutation_attempts"])==3 and usage0["counts"]=={"1000":1,"1002":1,"1003":0,"1006":1,"1007":0,"1008":0,"1009":0} and selector_rng_hash(selector0)=="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4" and not any(state0[x] for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation"))):raise RuntimeError("Stage40 hardened integrity mismatch")
 parent=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(ROOT),tree_id=production_tree_id(ROOT),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION);view=ProductionEvaluationAdapter().resolve(E,ROOT_VERIFIER_ID)
 tree=HypothesisTree(production_tree_id(ROOT),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(SOURCE));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0)
 for value in prior_results:tree.record_mutation_result(ROOT_VERIFIER_ID,MutationResult(**value))
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector.restore(selector0);started=time.perf_counter();tx=DurableSelectionTransaction(TX);selection=tx.select_and_commit(selector,tree);sample=selection["per_node"][0]
 if thompson_parameters(.475,3)!=(1.475,4.525) or sample["sampled_theta"]!=0.16942627903816385 or selection["rng_state_before_hash"]!="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4" or selection["rng_state_after_hash"]!="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d" or selection["selected_node_id"]!=ROOT_VERIFIER_ID:raise RuntimeError("Stage41 selector sentinel mismatch")
 failures=[EligibleFailure(**{k:x[k] for k in EligibleFailure.__dataclass_fields__}) for x in pool["entries"]];history=FailureUsageHistory()
 for index,seed in enumerate((1000,1002,1006),1):history.consume_at_mutation_start(next(x for x in failures if x.seed_id==seed),f"v3-production-selection-{index}")
 chosen=FailureSelector().select(parent.verifier_id,.475,failures,history);key=(history.count(chosen),chosen.episode_score,chosen.survival_months,chosen.seed_id)
 if key!=(0,.25,3,1007) or chosen.evidence_bundle_hash!="8a9a42122101d48a95db6cb8dde0b20504c8f3f353539391baf7ce874380be4e":raise RuntimeError("Stage41 failure selection mismatch")
 mi=ProductionMutationInputAdapter().build(parent,view,chosen);pipeline=deps.pipeline;mid=pipeline._stable_mutation_id(ROOT_VERIFIER_ID,mi.evaluation_ref.evaluation_id,mi.seed_id,mi.evidence_bundle_hash);prior=set(EXPECTED_PRIOR)
 for d in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"):
  for path in (ROOT/"GO/outputs/production_search"/d).rglob("mutation_results.jsonl"):prior.update(json.loads(x)["mutation_id"] for x in path.read_text(encoding="utf-8").splitlines() if x)
 if mid in prior or (ROOT/"GO/pm"/mid.removeprefix("sha256:")).exists():raise RuntimeError("mutation collision/replay")
 plan=pipeline.artifact_storage.preflight(mid);start={"sequence":4,"status":"STARTED","protocol_version":PROTOCOL_VERSION,"tree_id":production_tree_id(ROOT),"selection_index":4,"parent_verifier_id":ROOT_VERIFIER_ID,"selected_failure_seed":chosen.seed_id,"evidence_bundle_hash":chosen.evidence_bundle_hash,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"mutation_id":mid,"mutation_config_hash":MUTATION_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"critic_enums_hash":CRITIC_ENUMS_HASH,"renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":plan.layout_version,"artifact_path":plan.final_root,"deepest_planned_path_length":plan.deepest_length,"path_threshold":plan.threshold,"mutation_budget_before":"3/6"};history.consume_at_mutation_start(chosen,"v3-production-selection-4");usage={"entries":[asdict(x) for x in history.records],"counts":{str(s):history.count(next(x for x in failures if x.seed_id==s)) for s in ELIGIBLE_SEEDS},"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH};state={**state0,"status":"MUTATION_STARTED","selection_count":4,"physical_selector_invocation_count_observed":4,"mutation_starts":4,"pending_mutation":True,"next_required_action":"MUTATION_RESULT"};persist(tree,selector,state,[selection],[start],[],usage)
 result=pipeline.mutate(parent,mi.evaluation_ref,mi.seed_id)
 if result.mutation_id!=mid:raise RuntimeError("mutation ID mismatch")
 attempt=tree.record_mutation_result(ROOT_VERIFIER_ID,result);runtime=time.perf_counter()-started;total=state0["active_runtime_consumed_seconds"]+runtime;child=tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
 if result.status=="PIPELINE_ERROR":status,next_action,stop="FAILED","EXPLICIT_RECOVERY_REQUIRED","PIPELINE_ERROR"
 elif child:status,next_action,stop="READY_FOR_CHILD_EVALUATION","CHILD_TRAIN_1000_1009",None
 else:status,next_action,stop="READY_FOR_NEXT_SELECTION","FIFTH_THOMPSON_SELECTION",None
 tx.complete_pending({"selection_index":4,"status":"COMPLETED","mutation_id":mid,"mutation_status":result.status});selection["status"]="COMPLETED";results=[{"tree_id":production_tree_id(ROOT),"selection_index":4,"production":True,"artifact_hash":directory_hash(Path(result.artifact_path)),**result.to_dict()}];state.update(status=status,next_required_action=next_action,stop_reason=stop,pending_mutation=False,pending_selection=False,pending_recovery=False,pending_child_evaluation=bool(child),completed_mutations=4,active_runtime_consumed_seconds=total,remaining_active_runtime_seconds=172800-total,last_mutation_id=mid,last_mutation_status=result.status,stage41_production_runtime_seconds=runtime);snap,cp=persist(tree,selector,state,[selection],[start],results,usage);report={"preflight":deps.status,"readiness":ready,"selection":selection,"failure":{"selected_seed":chosen.seed_id,"sort_key":list(key),"bundle_hash":chosen.evidence_bundle_hash},"mutation_start":start,"usage":usage,"result":result.to_dict(),"attempt":asdict(attempt),"path_preflight":asdict(plan),"runtime_seconds":runtime,"total_runtime_seconds":total,"state":state,"tree":snap,"checkpoint_hash":h(cp)};atomic(OUT/"stage41_report.json",report);print(json.dumps(report,ensure_ascii=False,indent=2))
 if result.status=="PIPELINE_ERROR":raise SystemExit(2)
if __name__=="__main__":main()
