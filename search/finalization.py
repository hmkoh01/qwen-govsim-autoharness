from __future__ import annotations
import hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.mutation.storage import directory_hash

OUTCOME="NO_ADMITTED_HYPOTHESIS_BUDGET_EXHAUSTED"
EXPECTED_STATUSES=("PIPELINE_ERROR","STATIC_VALIDATION_FAILED","CRITIC_FAILED","STATIC_VALIDATION_FAILED","STATIC_VALIDATION_FAILED","CRITIC_FAILED")
EXPECTED_CODES=("FileNotFoundError","SYNTAX_ERROR","CriticOutputContractError","MISSING_VERIFY","MISSING_VERIFY","CriticOutputContractError")
EXPECTED_SEEDS=(1000,1002,1006,1007,1008,1009)
EXPECTED_RNG="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971"

class ProductionFinalizationIntegrityError(RuntimeError):pass
class SearchAlreadyFinalizedError(RuntimeError):pass

def sha_file(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def h(value)->str:return hashlib.sha256(canonical_json(value).encode()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def rows(path):return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x]
def atomic(path,value):
 path=Path(path);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(canonical_json(value),encoding="utf-8");os.replace(tmp,path)

def assert_not_finalized(search_root:Path,*,requested_mutation_budget:int=6,provenance:dict|None=None):
 marker=Path(search_root)/"finalization/PRODUCTION_SYNTHESIS_FROZEN.json"
 if marker.exists():
  frozen=read(marker)
  if requested_mutation_budget!=6:raise SearchAlreadyFinalizedError("same-tree mutation budget extension is forbidden")
  if provenance is not None and h(provenance)!=frozen["production_provenance_document_hash"]:raise SearchAlreadyFinalizedError("same-tree protocol change is forbidden")
  raise SearchAlreadyFinalizedError("production synthesis tree is frozen")

def validate_final_documents(state,tree,selections,starts,results,usage,recoveries):
 errors=[];root=next(x for x in tree["nodes"] if x["node_id"]==tree["root_node_id"])
 checks={"state":state.get("status")=="STOPPED_BUDGET","stop":state.get("stop_reason")=="BUDGET_EXHAUSTED","next":state.get("next_required_action")=="NONE_SEARCH_TERMINATED","h":root.get("train_heuristic")==.475,"n":root.get("pull_count")==6,"nodes":len(tree["nodes"])==1,"attempts":len(tree["mutation_attempts"])==6,"starts":len(starts)==6,"results":len(results)==6,"selections":len(selections)==6,"evaluations":len(tree["evaluations"])==1,"selector_calls":state.get("selection_calls")==6}
 errors += [k for k,v in checks.items() if not v]
 if tuple(x.get("status") for x in results)!=EXPECTED_STATUSES or tuple(x.get("failure_code") for x in results)!=EXPECTED_CODES:errors.append("mutation_sequence")
 if any(not any(r["selection_index"]==s["selection_index"] for r in results) for s in starts):errors.append("unresolved_start")
 if any(n.get("evaluation_status")=="PENDING_EVALUATION" for n in tree["nodes"]):errors.append("pending_child")
 if tuple(x["seed_id"] for x in usage)!=EXPECTED_SEEDS or any(x["usage_count"]!=1 for x in usage):errors.append("failure_usage")
 if len(recoveries)!=1 or recoveries[0].get("status")!="APPROVED":errors.append("recovery")
 for i,s in enumerate(selections):
  sample=s["per_node"][0];expected_beta=1.525+i
  if sample["heuristic"]!=.475 or sample["pull_count"]!=i or sample["alpha"]!=1.475 or sample["beta"]!=expected_beta:errors.append(f"posterior_{i+1}")
  if i and selections[i-1]["rng_state_after_hash"]!=s["rng_state_before_hash"]:errors.append(f"rng_chain_{i}")
 if selections[-1]["rng_state_after_hash"]!=EXPECTED_RNG:errors.append("final_rng")
 if errors:raise ProductionFinalizationIntegrityError("finalization preflight failed: "+",".join(errors))
 return root

def _artifact_root(workspace:Path,result:dict)->Path:
 mid=result["mutation_id"].removeprefix("sha256:")
 return workspace/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/mutations"/mid if result["selection_index"]==1 else workspace/"GO/pm"/mid

def finalize_production_synthesis(workspace:Path,search_root:Path)->dict:
 workspace,search_root=Path(workspace).resolve(),Path(search_root).resolve();out=search_root/"finalization"
 state=read(search_root/"orchestrator_state.json");tree=read(search_root/"tree_snapshot.json");provenance=read(search_root/"provenance.json")
 selections=rows(search_root/"selections.jsonl");starts=rows(search_root/"mutation_starts.jsonl");results=rows(search_root/"mutation_results.jsonl");usage=rows(search_root/"failure_usage.jsonl");recoveries=rows(search_root/"recoveries.jsonl")
 root=validate_final_documents(state,tree,selections,starts,results,usage,recoveries)
 exact={"protocol_version":"fishery-synthesis-train-v1","evaluation_protocol_hash":"438cb7eab6d31b60b7b039c1467ee4362c09d2a23f83f314ed62a781591b64d4","train_seed_manifest_hash":"85ec2ea3f0fe969af9951c5665e80807b6aeb42db174ea9b4976a6ec77cc7971","context_schema_version":"verifier-context-v2","static_validator_version":"generated-verifier-static-v2-context-v2","sandbox_profile":"admission","sandbox_config_hash":"2e5fe8666a724f0f14999a82a87c08c646400f6191da0df1fac00b47b862136e","critic_prompt_version":"critic-v3-constrained-evidence-refs","refiner_prompt_version":"refiner-v5-context-v2","failure_selection_version":"failure-selection-v1","heuristic_definition_version":"survival-centered-v1"}
 if any(provenance.get(k)!=v for k,v in exact.items()) or provenance.get("budget")!={"max_active_runtime_hours":48,"max_mutation_starts":6,"max_train_evaluations":7}:raise ProductionFinalizationIntegrityError("frozen protocol mismatch")
 audit=[]
 classifications=(("INFRASTRUCTURE_STORAGE_FAILURE","FileNotFoundError"),("REFINER_OUTPUT_STATIC_INVALID","SYNTAX_ERROR"),("CRITIC_OUTPUT_CONTRACT_REJECTED","PRESCRIPTIVE_NUMERIC_POLICY"),("REFINER_OUTPUT_STATIC_INVALID","MISSING_VERIFY"),("REFINER_OUTPUT_STATIC_INVALID","MISSING_VERIFY"),("CRITIC_OUTPUT_CONTRACT_REJECTED","PRESCRIPTIVE_NUMERIC_POLICY"))
 critic_pass=refiner_calls=source_generated=0
 for i,(start,result) in enumerate(zip(starts,results)):
  ar=_artifact_root(workspace,result);cm=read(ar/"critic/generation/metadata.json") if (ar/"critic/generation/metadata.json").exists() else None;rm=read(ar/"refiner/generation/metadata.json") if (ar/"refiner/generation/metadata.json").exists() else None;sv=read(ar/"validation/static_validation.json") if (ar/"validation/static_validation.json").exists() else None;sb=read(ar/"validation/sandbox_validation.json") if (ar/"validation/sandbox_validation.json").exists() else None
  critic_ok=bool(cm and cm.get("status")=="success");critic_pass+=critic_ok;refiner_calls+=int(result["refiner_calls"]);source_generated+=int(bool(rm and rm.get("verifier_id")))
  artifact_hash=result.get("artifact_hash") or directory_hash(ar)
  audit.append({"mutation_index":i+1,"selection_index":result["selection_index"],"parent_verifier_id":result["parent_verifier_id"],"parent_h":.475,"parent_pull_before":i,"parent_pull_after":i+1,"selected_failure_seed":start["selected_failure_seed"],"failure_usage_before":0,"failure_usage_after":1,"bundle_hash":start["evidence_bundle_hash"],"mutation_id":result["mutation_id"],"artifact_path":str(ar),"artifact_hash":artifact_hash,"critic_called":bool(result["critic_calls"]),"critic_status":cm.get("status") if cm else "NOT_CALLED","refiner_called":bool(result["refiner_calls"]),"refiner_status":rm.get("status") if rm else "NOT_CALLED","static_status":"PASS" if sv and sv.get("passed") else (result["failure_code"] if sv else "NOT_REACHED"),"sandbox_status":"PASS" if sb and sb.get("passed") else "NOT_REACHED","mutation_result_status":result["status"],"failure_stage":result["failure_stage"],"failure_code":result["failure_code"],"classification":classifications[i][0],"subtype":classifications[i][1],"admitted":result["admitted"],"noop":result["mutation_is_noop"],"runtime_seconds":result["runtime_seconds"]})
 funnel={"schema_version":"production-failure-funnel-v1","mutation_starts":6,"pipeline_infrastructure_passed":5,"critic_called":sum(x["critic_called"] for x in audit),"critic_contract_passed":critic_pass,"critic_contract_failed":sum(x["critic_status"]=="contract_error" for x in audit),"refiner_called":refiner_calls,"refiner_envelope_valid":sum(x["refiner_status"] in ("success","static_validation_failed") for x in audit),"source_generated":source_generated,"static_passed":sum(x["static_status"]=="PASS" for x in audit),"sandbox_called":sum(x["sandbox_status"]!="NOT_REACHED" for x in audit),"sandbox_passed":sum(x["sandbox_status"]=="PASS" for x in audit),"child_admitted":sum(x["admitted"] for x in audit),"primary_admission_rate":{"numerator":0,"denominator":6,"value":0.0},"infrastructure_excluded_admission_rate":{"numerator":0,"denominator":5,"value":0.0},"critic_contract_pass_rate":critic_pass/5,"refiner_static_valid_rate":0.0}
 final={"schema_version":"production-synthesis-final-v1","protocol_version":provenance["protocol_version"],"production_provenance_hash":tree["tree_id"].removeprefix("sha256:"),"tree_id":tree["tree_id"],"root_verifier_id":root["verifier_id"],"root_role":"PERMISSIVE_INITIALIZATION_ROOT","root_evaluation_id":root["train_evaluation_id"],"root_train_h":.475,"root_survival_rate":.3,"root_mean_survival_months":5.7,"root_failure_episodes":7,"root_full_survival_episodes":3,"node_count":1,"evaluated_node_count":1,"selector_calls":6,"mutation_budget_max":6,"mutation_starts":6,"completed_mutations":6,"evaluation_budget_max":7,"evaluations_completed":1,"admitted_child_count":0,"final_state":"STOPPED_BUDGET","stop_reason":"BUDGET_EXHAUSTED","next_action":"NONE_SEARCH_TERMINATED","final_rng_state_hash":EXPECTED_RNG,"active_runtime_seconds":state["active_runtime_consumed_seconds"],"active_runtime_hours":state["active_runtime_consumed_seconds"]/3600,"validation_access_count":0,"validation_rollout_count":0,"test_access_count":0,"test_rollout_count":0,"synthesis_outcome":OUTCOME,"condition_3_availability":"NOT_AVAILABLE_FROM_THIS_SYNTHESIS_RUN","scientific_conclusion":"The frozen production synthesis search terminated after the pre-registered six mutation starts without admitting a synthesized verifier hypothesis."}
 no_admitted={"tree_id":tree["tree_id"],"protocol_version":provenance["protocol_version"],"status":"NO_ADMITTED_VERIFIER","admitted_verifier_id":None,"reason":OUTCOME,"root_is_not_learned_candidate":True,"validation_allowed":False,"test_allowed":False}
 thompson={"selections":[{"selection_index":s["selection_index"],**s["per_node"][0],"rng_before":s["rng_state_before_hash"],"rng_after":s["rng_state_after_hash"]} for s in selections],"rng_chain_valid":True,"final_rng_hash":EXPECTED_RNG}
 output_values={"synthesis_final.json":final,"mutation_audit.json":{"schema_version":"production-mutation-audit-v1","mutations":audit,"thompson_audit":thompson,"failure_selection_sequence":[x["seed_id"] for x in usage],"failure_usage":{str(x["seed_id"]):x["usage_count"] for x in usage}|{"1003":0}},"failure_funnel.json":funnel,"final_checkpoint_verification.json":{"status":"PASS","tree_state_hash":sha_file(search_root/"tree_snapshot.json"),"selector_state_hash":sha_file(search_root/"selector_state.json"),"checkpoint_hash":sha_file(search_root/"checkpoint.json"),"pull_count_matches_results":True,"rng_chain_valid":True,"unresolved_mutation_starts":0,"pending_children":0},"NO_ADMITTED_VERIFIER.json":no_admitted}
 out.mkdir(parents=True,exist_ok=True)
 for name,value in output_values.items():
  path=out/name
  if path.exists() and read(path)!=value:raise ProductionFinalizationIntegrityError(f"conflicting finalization artifact: {name}")
  if not path.exists():atomic(path,value)
 core=[workspace/"GO/protocols/fishery_synthesis_train_v1.json",workspace/"GO/baselines/manifest.json",workspace/"GO/verifiers/root/verifier.py",workspace/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/aggregate.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/failure_pool.json"]
 core += [search_root/x for x in ("tree_snapshot.json","selector_state.json","orchestrator_state.json","checkpoint.json","selections.jsonl","mutation_starts.jsonl","mutation_results.jsonl","failure_usage.jsonl","recoveries.jsonl")]
 core += [search_root/f"stage{i}_report.json" for i in range(19,24)]+[_artifact_root(workspace,r)/"mutation_result.json" for r in results]+[out/x for x in output_values]
 entries={str(p.relative_to(workspace)).replace("\\","/"):sha_file(p) for p in core};manifest_hash=h(entries)
 identity={"tree_id":tree["tree_id"],"protocol_version":provenance["protocol_version"],"production_provenance_hash":tree["tree_id"].removeprefix("sha256:"),"final_tree_state_hash":sha_file(search_root/"tree_snapshot.json"),"final_selector_state_hash":sha_file(search_root/"selector_state.json"),"final_checkpoint_hash":sha_file(search_root/"checkpoint.json"),"mutation_results_log_hash":sha_file(search_root/"mutation_results.jsonl"),"artifact_manifest_hash":manifest_hash,"synthesis_outcome":OUTCOME};finalization_id="sha256:"+h(identity)
 marker={"tree_id":tree["tree_id"],"finalization_id":finalization_id,"status":"FROZEN","reason":"BUDGET_EXHAUSTED","frozen_protocol_version":provenance["protocol_version"],"frozen_at":datetime.now(timezone.utc).isoformat(),"allow_resume":False,"allow_new_mutation":False,"production_provenance_document_hash":h(provenance)}
 marker_path=out/"PRODUCTION_SYNTHESIS_FROZEN.json"
 if marker_path.exists():
  old=read(marker_path);marker["frozen_at"]=old["frozen_at"]
  if old!=marker:raise ProductionFinalizationIntegrityError("conflicting freeze marker")
 else:atomic(marker_path,marker)
 manifest={"schema_version":"production-synthesis-artifact-manifest-v1","entries":entries,"production_synthesis_final_manifest_hash":manifest_hash,"finalization_id":finalization_id,"supplemental":{"freeze_marker_sha256":sha_file(marker_path)}}
 mp=out/"artifact_manifest.json"
 if mp.exists() and read(mp)!=manifest:raise ProductionFinalizationIntegrityError("immutable artifact hash changed after freeze")
 if not mp.exists():atomic(mp,manifest)
 return {"finalization_id":finalization_id,"manifest_hash":manifest_hash,"funnel":funnel,"final":final,"marker":marker,"audit":audit}
