from __future__ import annotations
import hashlib,json,os
from decimal import Decimal
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.search.finalization import SearchAlreadyFinalizedError

OUTCOME="NO_ADMITTED_HYPOTHESIS_BUDGET_EXHAUSTED";TREE="sha256:6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c";FINAL_RNG="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971"
SEEDS=(1000,1002,1006,1007,1008,1009);THETAS=(.8024647698009644,.24135501842857493,.3640035867371598,.16942627903816385,.49273351713663044,.18383695266272776)
STATUSES=("STATIC_VALIDATION_FAILED","STATIC_VALIDATION_FAILED","CRITIC_FAILED","CRITIC_FAILED","CRITIC_FAILED","CRITIC_FAILED")
PRIMARY=("FORBIDDEN_TOP_LEVEL","FORBIDDEN_TOP_LEVEL","duplicate mechanism","invalid JSON","invalid JSON","duplicate mechanism")
MIDS=("499ba503365253b07fd780c8dcd8979b53723104051f7f7cb3296f869975245d","26b3909092a68501b144b87e64f59f516a66a89fef0cd6ce7ba5b3b8c66625c5","00dc054d8943a572532a80f47561263df3defeca3717d6cc33b5f069ec80b17b","eb7293c182f85034a933793668fd3d98487f23278a8954b5fc80084e5cd4f5d8","f682bf8fadaf10f95abbcf2f4b34c31b49b34ef84b9db072129eff1079bc1fe8","40e676d0ef12004189a917dd5fb315cfb453f564907e01efc79c9f813b32efe4")
class V3FinalizationIntegrityError(RuntimeError):pass
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def sha_file(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def h(v):return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def atomic(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);q=p.with_suffix(p.suffix+".tmp")
 with q.open("w",encoding="utf-8") as f:f.write(canonical_json(v));f.flush();os.fsync(f.fileno())
 os.replace(q,p)
def one_line(p):return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x]
def stage_docs(search):
 stages=[Path(search)/f"stage{i}" for i in range(38,44)]
 return ([read(x/"selection_transaction/committed_selection.json") for x in stages],[one_line(x/"mutation_starts.jsonl")[0] for x in stages],[one_line(x/"mutation_results.jsonl")[0] for x in stages],[read(x/f"stage{i}_report.json") for i,x in zip(range(38,44),stages)])
def validate_final_state(state,tree,selections,starts,results,usage):
 root=tree["nodes"][0];checks={"state":state.get("status")=="STOPPED_BUDGET","stop":state.get("stop_reason")=="BUDGET_EXHAUSTED","next":state.get("next_required_action")=="NONE_SEARCH_TERMINATED","h":root.get("train_heuristic")==.475,"n":root.get("pull_count")==6,"nodes":len(tree["nodes"])==1,"evaluated":len(tree["evaluations"])==1,"attempts":len(tree["mutation_attempts"])==6,"starts":len(starts)==6,"results":len(results)==6,"selections":len(selections)==6,"committed":state.get("selection_count")==6,"physical":state.get("physical_selector_invocation_count_observed")==6,"discarded":state.get("discarded_selector_invocation_count")==0,"budget":state.get("mutation_starts")==state.get("completed_mutations")==6 and state.get("mutation_budget_consumed")==6 and state.get("mutation_budget_max")==6,"evaluation":state.get("evaluations_consumed")==1,"pending":not any(state.get(x,False) for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation"))}
 errors=[k for k,v in checks.items() if not v]
 if tuple(x["status"] for x in results)!=STATUSES or any(x.get("admitted") for x in results):errors.append("mutation_statuses")
 if tuple(x["selected_failure_seed"] for x in starts)!=SEEDS:errors.append("failure_sequence")
 if usage.get("counts")!={"1000":1,"1002":1,"1003":0,"1006":1,"1007":1,"1008":1,"1009":1}:errors.append("failure_usage")
 for i,s in enumerate(selections):
  n=s["per_node"][0]
  if s["selection_index"]!=i+1 or n["heuristic"]!=.475 or n["pull_count"]!=i or n["alpha"]!=1.475 or n["beta"]!=1.525+i or n["sampled_theta"]!=THETAS[i]:errors.append(f"selection_{i+1}")
  if i and selections[i-1]["rng_state_after_hash"]!=s["rng_state_before_hash"]:errors.append(f"rng_chain_{i}")
 if selections[0]["rng_state_before_hash"]!="d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2" or selections[-1]["rng_state_after_hash"]!=FINAL_RNG:errors.append("rng_endpoints")
 if errors:raise V3FinalizationIntegrityError("V3 finalization preflight failed: "+",".join(errors))
 return root
def assert_v3_not_finalized(search,*,requested_mutation_budget=6,provenance=None):
 marker=Path(search)/"finalization/PRODUCTION_SYNTHESIS_FROZEN.json"
 if marker.exists():
  frozen=read(marker)
  if requested_mutation_budget!=6:raise SearchAlreadyFinalizedError("same-tree mutation budget extension is forbidden")
  if provenance is not None and h(provenance)!=frozen["production_provenance_document_hash"]:raise SearchAlreadyFinalizedError("same-tree protocol change is forbidden")
  raise SearchAlreadyFinalizedError("production synthesis tree is frozen")
def finalize_v3(workspace,search):
 workspace=Path(workspace).resolve();search=Path(search).resolve();out=search/"finalization"
 if (out/"artifact_manifest.json").exists():
  for rel,digest in read(out/"artifact_manifest.json")["entries"].items():
   if not (workspace/rel).exists() or sha_file(workspace/rel)!=digest:raise V3FinalizationIntegrityError("immutable artifact hash changed after freeze")
 state=read(search/"stage43/orchestrator_state.json");tree=read(search/"stage43/tree_snapshot.json");usage=read(search/"stage43/failure_usage.json");prov=read(workspace/"GO/protocols/fishery_synthesis_train_v3.json");freeze=read(workspace/"GO/protocols/fishery_synthesis_train_v3_freeze.json");carry=read(workspace/"GO/protocols/fishery_synthesis_train_v3_root_carry_forward.json");selections,starts,results,reports=stage_docs(search);root=validate_final_state(state,tree,selections,starts,results,usage)
 exact={"protocol_version":"fishery-synthesis-train-v3","critic_prompt_version":"critic-v5-closed-enum-evidence-diagnosis","critic_output_schema_version":"critic-diagnostic-v5-enum","diagnosis_renderer_version":"critic-v5-to-refiner-v6-canonical-json-v1","refiner_prompt_version":"refiner-v6-exact-verify-source","refiner_output_schema_version":"refiner-source-envelope-v2","mutation_config_hash":"023d7d444e8ca83ab74ac7a1400821d9df88c843b3dbd7c010c83ff09a5076b6","static_validator_version":"generated-verifier-static-v2-context-v2","sandbox_profile":"admission","sandbox_config_hash":"2e5fe8666a724f0f14999a82a87c08c646400f6191da0df1fac00b47b862136e","failure_selection_version":"failure-selection-v1"}
 if any(prov.get(k)!=v for k,v in exact.items()) or TREE!="sha256:"+h(prov) or freeze["precomputed_tree_id"]!=TREE or carry["certificate_id"]!="sha256:50eb81b7fc5746f64ee689cb393d502bcb78b40a7660d6d7cf205433d69f7272":raise V3FinalizationIntegrityError("frozen V3 identity mismatch")
 audits=[];json_valid=contract_pass=renderer_calls=refiner_calls=sources=static_calls=static_pass=sandbox_calls=0
 for i,(start,result) in enumerate(zip(starts,results)):
  ar=workspace/"GO/pm"/MIDS[i];mr=read(ar/"mutation_result.json");cm=read(ar/"critic/generation/metadata.json");raw=read(ar/"critic/generation/raw_response.json");rm=read(ar/"refiner/generation/metadata.json") if (ar/"refiner/generation/metadata.json").exists() else None;sv=read(ar/"validation/static_validation.json") if (ar/"validation/static_validation.json").exists() else None;renderer=ar/"critic/generation/renderer.json"
  if mr["mutation_id"]!="sha256:"+MIDS[i] or mr["status"]!=STATUSES[i] or PRIMARY[i] not in (mr.get("sanitized_error") or mr.get("failure_code") or ""):raise V3FinalizationIntegrityError(f"mutation {i+1} history mismatch")
  valid=cm.get("json_status")!="invalid";passed=cm.get("contract_result")=="PASS";json_valid+=valid;contract_pass+=passed;renderer_calls+=renderer.exists();refiner_calls+=int(rm is not None);sources+=int(bool(rm and (ar/"refiner/generation/candidate_verifier.py").exists()));static_calls+=int(sv is not None);static_pass+=int(bool(sv and sv["passed"]));sandbox_calls+=int((ar/"validation/sandbox_validation.json").exists())
  if i in (0,1) and not(passed and renderer.exists() and rm and rm["envelope_status"]=="valid" and rm["raw_source_modified"] is False and sv and not sv["passed"] and sv["errors"][0]["code"]=="FORBIDDEN_TOP_LEVEL"):raise V3FinalizationIntegrityError(f"mutation {i+1} downstream mismatch")
  if i in (2,5) and (valid is not True or "duplicate mechanism" not in cm["error"] or renderer.exists()):raise V3FinalizationIntegrityError(f"mutation {i+1} duplicate mismatch")
  if i in (3,4) and not(cm["json_status"]=="invalid" and raw["done_reason"]=="length" and cm["completion_tokens"]==4096 and not renderer.exists()):raise V3FinalizationIntegrityError(f"mutation {i+1} invalid JSON mismatch")
  audits.append({"mutation_index":i+1,"mutation_id":mr["mutation_id"],"seed_id":start["selected_failure_seed"],"bundle_hash":start["evidence_bundle_hash"],"status":mr["status"],"primary":PRIMARY[i],"critic_called":mr["critic_calls"]==1,"critic_json_valid":valid,"critic_contract_passed":passed,"renderer_called":renderer.exists(),"renderer_semantic_rewrite":cm.get("renderer",{}).get("semantic_rewrite"),"refiner_called":rm is not None,"refiner_envelope_valid":bool(rm and rm["envelope_status"]=="valid"),"raw_source_modified":rm.get("raw_source_modified") if rm else None,"static_status":"PASS" if sv and sv["passed"] else ("FAIL" if sv else "NOT_REACHED"),"static_errors":[x["code"] for x in sv["errors"]] if sv else [],"sandbox_status":"NOT_REACHED","admitted":False,"critic_done_reason":raw.get("done_reason")})
 if (json_valid,contract_pass,renderer_calls,refiner_calls,sources,static_calls,static_pass,sandbox_calls)!=(4,2,2,2,2,2,0,0):raise V3FinalizationIntegrityError("funnel mismatch")
 measured=sum((Decimal(str(x["runtime_seconds"])) for x in reports),Decimal(0));debit=Decimal("15850.547649");accounted=Decimal(str(state["active_runtime_consumed_seconds"]));expected=180.79519450000953
 if float(measured)!=expected or float(debit+measured)!=float(accounted):raise V3FinalizationIntegrityError("runtime ledger mismatch")
 runtime={"schema_version":"v3-runtime-accounting-v1","root_evaluation_fairness_debit_seconds":float(debit),"measured_v3_mutation_transaction_seconds":float(measured),"accounted_active_runtime_seconds":float(accounted),"accounted_remaining_seconds":float(Decimal(172800)-accounted),"physical_v3_root_reruns":0,"unmeasured_v3_compute_present":False,"runtime_budget_ledger_complete":True,"wording":"accounted active-runtime ledger; fairness debit is not new V3 physical compute"}
 critic={"schema_version":"v3-critic-v5-funnel-v1","mutation_starts":6,"critic_calls":6,"json_valid_outputs":4,"invalid_json_outputs":2,"critic_contract_passes":2,"critic_contract_failures":4,"duplicate_mechanism_primary_failures":2,"invalid_json_primary_failures":2,"critic_retries":0,"json_valid_rate":{"numerator":4,"denominator":6},"contract_pass_rate":{"numerator":2,"denominator":6}}
 refiner={"schema_version":"v3-refiner-static-funnel-v1","renderer_calls":2,"renderer_semantic_rewrites":0,"renderer_failures":0,"refiner_calls":2,"valid_envelopes":2,"generated_sources":2,"refiner_not_reached":4,"static_calls":2,"static_passes":0,"static_failures":2,"static_primary_errors":{"FORBIDDEN_TOP_LEVEL":2},"sandbox_calls":0,"sandbox_passes":0,"sandbox_failures":0,"sandbox_status":"NOT_REACHED","admitted_children":0,"interpretation":"Refiner V6 was reached in two of six V3 mutation attempts. Both reached calls returned valid source envelopes, but the generated sources failed the frozen static validator."}
 thompson={"schema_version":"v3-thompson-audit-v1","selections":[{"selection_index":i+1,"root_h":.475,"root_n_before":i,"alpha":s["per_node"][0]["alpha"],"beta":s["per_node"][0]["beta"],"theta":s["per_node"][0]["sampled_theta"],"rng_before":s["rng_state_before_hash"],"rng_after":s["rng_state_after_hash"]} for i,s in enumerate(selections)],"rng_chain_valid":True,"initial_rng_hash":selections[0]["rng_state_before_hash"],"final_rng_hash":FINAL_RNG,"committed":6,"physical":6,"discarded":0}
 failure={"schema_version":"v3-failure-selection-audit-v1","sequence":[x["selected_failure_seed"] for x in starts],"final_usage":usage["counts"],"unused_eligible_seeds":[1003],"unused_reason":"NORMAL_MUTATION_BUDGET_EXHAUSTION"}
 final={"schema_version":"production-synthesis-final-v3","protocol_version":prov["protocol_version"],"production_provenance_hash":TREE.removeprefix("sha256:"),"tree_id":TREE,"predecessor_protocol_version":prov["predecessor_protocol_version"],"predecessor_tree_id":prov["predecessor_tree_id"],"predecessor_finalization_id":prov["predecessor_finalization_id"],"predecessor_manifest_hash":prov["predecessor_manifest_hash"],"root_verifier_id":root["verifier_id"],"root_admission_id":root["v3_admission_id"],"carry_forward_certificate_id":carry["certificate_id"],"source_root_evaluation_id":root["source_evaluation_id"],"root_evaluation_reference_id":root["evaluation_reference_id"],"root_role":root["role"],"root_train_h":.475,"root_mean_survival_months":5.7,"root_survival_rate":.3,"root_n":6,"node_count":1,"evaluated_node_count":1,"pending_node_count":0,"mutation_starts":6,"mutation_results":6,"mutation_budget_max":6,"evaluation_count":1,"evaluation_budget_max":7,"committed_selection_count":6,"physical_selector_invocation_count":6,"discarded_selector_invocation_count":0,"critic_calls":6,"critic_contract_passes":2,"renderer_calls":2,"refiner_calls":2,"generated_source_count":2,"static_calls":2,"static_passes":0,"sandbox_calls":0,"sandbox_passes":0,"admitted_child_count":0,"final_rng_hash":FINAL_RNG,"accounted_active_runtime_seconds":float(accounted),"measured_v3_mutation_transaction_seconds":float(measured),"search_state":"STOPPED_BUDGET","stop_reason":"BUDGET_EXHAUSTED","next_action":"NONE_SEARCH_TERMINATED","synthesis_outcome":OUTCOME,"condition_3_availability":"NOT_AVAILABLE_FROM_THIS_SYNTHESIS_RUN","validation_access_count":0,"validation_rollout_count":0,"test_access_count":0,"test_rollout_count":0}
 no={"protocol_version":prov["protocol_version"],"tree_id":TREE,"status":"NO_ADMITTED_VERIFIER","admitted_verifier_id":None,"reason":OUTCOME,"root_is_not_learned_candidate":True,"validation_allowed":False,"test_allowed":False}
 values={"synthesis_final.json":final,"mutation_audit.json":{"schema_version":"v3-mutation-audit-v1","mutations":audits},"critic_v5_funnel.json":critic,"refiner_static_funnel.json":refiner,"thompson_audit.json":thompson,"failure_selection_audit.json":failure,"runtime_accounting.json":runtime,"NO_ADMITTED_VERIFIER.json":no}
 out.mkdir(parents=True,exist_ok=True)
 for name,value in values.items():
  p=out/name
  if p.exists() and read(p)!=value:raise V3FinalizationIntegrityError("conflicting finalization artifact: "+name)
  if not p.exists():atomic(p,value)
 immutable=[workspace/"GO/protocols/fishery_synthesis_train_v3.json",workspace/"GO/protocols/fishery_synthesis_train_v3_freeze.json",workspace/"GO/protocols/fishery_synthesis_train_v3_root_carry_forward.json",workspace/"GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",workspace/"GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/V3_ROOT_ADMISSION_READY.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/aggregate.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/failure_pool.json"]
 immutable += [p for p in search.rglob("*") if p.is_file() and out not in p.parents]
 immutable += [p for mid in MIDS for p in (workspace/"GO/pm"/mid).rglob("*") if p.is_file()]
 immutable += [out/x for x in values]
 entries={str(p.relative_to(workspace)).replace("\\","/"):sha_file(p) for p in sorted(set(immutable))};mh=h(entries);identity={"protocol_version":prov["protocol_version"],"production_provenance_hash":TREE.removeprefix("sha256:"),"tree_id":TREE,"final_tree_state_hash":sha_file(search/"stage43/tree_snapshot.json"),"root_verifier_id":root["verifier_id"],"root_h":.475,"root_n":6,"root_admission_id":root["v3_admission_id"],"carry_forward_certificate_id":carry["certificate_id"],"mutation_results_hash":h(results),"final_selector_state_hash":sha_file(search/"stage43/selector_state.json"),"final_rng_hash":FINAL_RNG,"runtime_audit_hash":h(runtime),"funnel_audit_hash":h({"critic":critic,"refiner_static":refiner}),"manifest_hash":mh,"synthesis_outcome":OUTCOME};fid="sha256:"+h(identity)
 marker={"protocol_version":prov["protocol_version"],"tree_id":TREE,"finalization_id":fid,"status":"FROZEN","reason":"BUDGET_EXHAUSTED","allow_resume":False,"allow_new_mutation":False,"allow_selector":False,"production_provenance_document_hash":h(prov)};mp=out/"PRODUCTION_SYNTHESIS_FROZEN.json"
 if mp.exists() and read(mp)!=marker:raise V3FinalizationIntegrityError("conflicting freeze marker")
 if not mp.exists():atomic(mp,marker)
 manifest={"schema_version":"v3-production-synthesis-artifact-manifest-v1","entries":entries,"v3_production_synthesis_final_manifest_hash":mh,"finalization_id":fid,"supplemental":{"freeze_marker_sha256":sha_file(mp)}};ap=out/"artifact_manifest.json"
 if ap.exists() and read(ap)!=manifest:raise V3FinalizationIntegrityError("conflicting finalization manifest")
 if not ap.exists():atomic(ap,manifest)
 return {"finalization_id":fid,"manifest_hash":mh,"final":final,"critic":critic,"refiner_static":refiner,"runtime":runtime,"marker":marker,"audit":audits}
