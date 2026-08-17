from __future__ import annotations
import hashlib,json,os
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.search.finalization import SearchAlreadyFinalizedError

OUTCOME="NO_ADMITTED_HYPOTHESIS_BUDGET_EXHAUSTED"
TREE="sha256:28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
FINAL_RNG="f9c2141a505941e853f9e8f2001dc51c9df3bf71a779f1a45aa57a15e8657971"
THETAS=(.8024647698009644,.24135501842857493,.3640035867371598,.16942627903816385,.49273351713663044,.18383695266272776)
SEEDS=(1000,1002,1006,1007,1008,1009)
class V2FinalizationIntegrityError(RuntimeError):pass
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def sha_file(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def h(v):return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def atomic(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);q=p.with_suffix(p.suffix+".tmp");q.write_text(canonical_json(v),encoding="utf-8");os.replace(q,p)
def stage_docs(search):
 search=Path(search);stages=[search/"runtime",*[search/f"stage{i}" for i in range(29,34)]]
 selections=[read(stages[0]/"selections.jsonl") if False else json.loads((stages[0]/"selections.jsonl").read_text(encoding="utf-8").splitlines()[0])]+[read(x/"selection_transaction/committed_selection.json") for x in stages[1:]]
 starts=[json.loads((stages[0]/"mutation_starts.jsonl").read_text(encoding="utf-8").splitlines()[0])]+[read(x/"mutation_start.json") for x in stages[1:]]
 results=[json.loads((stages[0]/"mutation_results.jsonl").read_text(encoding="utf-8").splitlines()[0])]+[read(x/"mutation_result.json") for x in stages[1:]]
 reports=[read(stages[0]/"stage28_report.json")]+[read(x/f"stage{i}_report.json") for i,x in zip(range(29,34),stages[1:])]
 return selections,starts,results,reports
def validate_final_state(state,tree,selections,starts,results,usage,incident,resolution):
 root=tree["nodes"][0];errors=[]
 checks={"state":state.get("status")=="STOPPED_BUDGET","stop":state.get("stop_reason")=="BUDGET_EXHAUSTED","next":state.get("next_required_action")=="NONE_SEARCH_TERMINATED","h":root.get("train_heuristic")==.475,"n":root.get("pull_count")==6,"nodes":len(tree["nodes"])==1,"attempts":len(tree["mutation_attempts"])==6,"starts":len(starts)==6,"results":len(results)==6,"selections":len(selections)==6,"committed":state.get("selection_count")==6,"physical":state.get("physical_selector_invocation_count_observed")==8,"discarded":state.get("historical_discarded_selector_invocations")==2,"selector_sum":8==6+2,"evaluations":state.get("evaluations_consumed")==1 and len(tree["evaluations"])==1,"pending":not any(state.get(x,False) for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation"))}
 errors += [k for k,v in checks.items() if not v]
 if any(x.get("status")!="CRITIC_FAILED" or x.get("failure_code")!="CriticV4ContractError" or x.get("admitted") for x in results):errors.append("mutation_history")
 if [x["selected_failure_seed"] for x in starts]!=list(SEEDS):errors.append("failure_sequence")
 expected_usage={"1000":1,"1002":1,"1003":0,"1006":1,"1007":1,"1008":1,"1009":1}
 if usage.get("counts")!=expected_usage:errors.append("failure_usage")
 for i,s in enumerate(selections):
  n=s["per_node"][0]
  if s["selection_index"]!=i+1 or n["heuristic"]!=.475 or n["pull_count"]!=i or n["alpha"]!=1.475 or n["beta"]!=1.525+i or n["sampled_theta"]!=THETAS[i]:errors.append(f"selection_{i+1}")
  if i and selections[i-1]["rng_state_after_hash"]!=s["rng_state_before_hash"]:errors.append(f"rng_chain_{i}")
 if selections[-1]["rng_state_after_hash"]!=FINAL_RNG:errors.append("final_rng")
 if incident.get("incident_id")!="sha256:497e3a83dd1997f596977bda89dfac29de00c139da26d97cdbe86c0d610b60da" or incident.get("stage28_original_verdict")!="FAIL" or not incident.get("unmeasured_precommit_selector_compute") or incident.get("discarded_invocation_count")!=2:errors.append("incident")
 if resolution.get("status")!="RESOLVED" or resolution.get("disposition")!="COMMITTED_TRAJECTORY_PRESERVED_CONTINUATION_ALLOWED":errors.append("incident_resolution")
 if state.get("stage31_unmeasured_precommit_compute") is not True:errors.append("stage31_runtime_diagnostic")
 if errors:raise V2FinalizationIntegrityError("V2 finalization preflight failed: "+",".join(errors))
 return root
def assert_v2_not_finalized(search,*,requested_mutation_budget=6,provenance=None):
 marker=Path(search)/"finalization/PRODUCTION_SYNTHESIS_FROZEN.json"
 if marker.exists():
  frozen=read(marker)
  if requested_mutation_budget!=6:raise SearchAlreadyFinalizedError("same-tree mutation budget extension is forbidden")
  if provenance is not None and h(provenance)!=frozen["production_provenance_document_hash"]:raise SearchAlreadyFinalizedError("same-tree protocol change is forbidden")
  raise SearchAlreadyFinalizedError("production synthesis tree is frozen")
def finalize_v2(workspace,search):
 workspace=Path(workspace).resolve();search=Path(search).resolve();out=search/"finalization"
 if (out/"artifact_manifest.json").exists():
  prior=read(out/"artifact_manifest.json")
  for rel,digest in prior["entries"].items():
   if not (workspace/rel).exists() or sha_file(workspace/rel)!=digest:raise V2FinalizationIntegrityError("immutable artifact hash changed after freeze")
 state=read(search/"stage33/orchestrator_state.json");tree=read(search/"stage33/tree_snapshot.json");usage=read(search/"stage33/failure_usage.json");prov=read(search/"provenance.json");incident=json.loads((search/"runtime/incidents.jsonl").read_text(encoding="utf-8").splitlines()[0]);resolution=read(search/"runtime/incident_resolution.json");selections,starts,results,reports=stage_docs(search)
 root=validate_final_state(state,tree,selections,starts,results,usage,incident,resolution)
 exact={"protocol_version":"fishery-synthesis-train-v2","critic_prompt_version":"critic-v4-diagnostic-only-constrained-refs","critic_output_schema_version":"critic-diagnostic-v4","refiner_prompt_version":"refiner-v6-exact-verify-source","refiner_output_schema_version":"refiner-source-envelope-v2","mutation_config_hash":"1c87ecbfd1723fdff75f3a1f72113acba0f9295c803caacf004b72a68dcf8ad3","context_schema_version":"verifier-context-v2","failure_selection_version":"failure-selection-v1","static_validator_version":"generated-verifier-static-v2-context-v2","sandbox_profile":"admission","sandbox_config_hash":"2e5fe8666a724f0f14999a82a87c08c646400f6191da0df1fac00b47b862136e"}
 if any(prov.get(k)!=v for k,v in exact.items()) or prov.get("budget")!={"max_active_runtime_hours":48,"max_mutation_starts":6,"max_train_evaluations":7} or TREE!="sha256:"+h(prov):raise V2FinalizationIntegrityError("frozen V2 protocol mismatch")
 audits=[];json_valid=semantic_reject=0
 for i,(start,result) in enumerate(zip(starts,results)):
  ar=workspace/"GO/pm"/result["mutation_id"].removeprefix("sha256:");meta=read(ar/"critic/generation/metadata.json");err=meta.get("error","");valid="invalid JSON" not in err;json_valid+=valid;semantic_reject+=int("prescriptive or numeric policy" in err);subtype="INVALID_JSON" if not valid else "PRESCRIPTIVE_OR_NUMERIC_POLICY"
  audits.append({"mutation_index":i+1,"selection_index":i+1,"parent_verifier_id":result["parent_verifier_id"],"parent_h":.475,"parent_pull_before":i,"parent_pull_after":i+1,"selected_failure_seed":start["selected_failure_seed"],"bundle_hash":start["evidence_bundle_hash"],"mutation_id":result["mutation_id"],"artifact_path":str(ar),"artifact_hash":result["artifact_hash"],"critic_called":result["critic_calls"]==1,"critic_status":meta["status"],"critic_json_valid":valid,"critic_semantic_contract_passed":False,"refiner_called":False,"static_status":"NOT_REACHED","sandbox_status":"NOT_REACHED","mutation_result_status":result["status"],"failure_stage":result["failure_stage"],"failure_code":result["failure_code"],"classification":"CRITIC_OUTPUT_CONTRACT_REJECTED","subtype":subtype,"admitted":False,"noop":False,"runtime_seconds":result["runtime_seconds"]})
 measured=sum((Decimal(str(x["runtime_seconds"])) for x in reports),Decimal("0"));accounted=Decimal(str(state["active_runtime_consumed_seconds"]));debit=Decimal("15850.547649")
 runtime={"schema_version":"v2-runtime-accounting-v1","root_evaluation_fairness_debit_seconds":float(debit),"measured_v2_mutation_transaction_seconds":float(measured),"measured_plus_debit_seconds":float(debit+measured),"accounted_active_runtime_seconds":float(accounted),"ledger_consistent":abs(debit+measured-accounted)<=Decimal("0.000000001"),"accounted_remaining_runtime_seconds":float(Decimal("172800")-accounted),"unmeasured_compute_present":True,"unmeasured_compute_sources":[{"stage":28,"type":"discarded selector invocations","attempt_count":2,"runtime_debit_added_seconds":0,"reason":"NO_TRUSTWORTHY_DURATION_SOURCE"},{"stage":31,"type":"precommit work","runtime_debit_added_seconds":0,"reason":"NO_TRUSTWORTHY_DURATION_SOURCE"}],"stage28_unmeasured_precommit_selector_compute":True,"stage28_unmeasured_attempt_count":2,"stage28_runtime_debit_added_seconds":0,"stage28_runtime_debit_reason":"NO_TRUSTWORTHY_DURATION_SOURCE","stage31_unmeasured_precommit_compute":True,"stage31_runtime_debit_added_seconds":0,"stage31_runtime_debit_reason":"NO_TRUSTWORTHY_DURATION_SOURCE","runtime_accounting_complete":False,"wording":"accounted active runtime; not exact total physical compute"}
 funnel={"schema_version":"v2-critic-failure-funnel-v1","mutation_starts":6,"critic_calls":6,"critic_json_valid":json_valid,"critic_invalid_json":6-json_valid,"critic_semantic_contract_passed":0,"critic_numeric_or_prescriptive_rejected":semantic_reject,"refiner_calls":0,"generated_source":0,"static_calls":0,"static_passed":0,"sandbox_calls":0,"sandbox_passed":0,"admitted_children":0,"primary_admission_rate":{"numerator":0,"denominator":6,"value":0.0},"critic_contract_pass_rate":{"numerator":0,"denominator":6,"value":0.0},"json_valid_diagnostic_rate":{"numerator":json_valid,"denominator":6,"value":json_valid/6},"interpretation":"Refiner V6 was never reached because no Critic V4 output passed the frozen Critic contract."}
 thompson=[{"selection_index":i+1,"root_h":.475,"root_n_before":i,"alpha":s["per_node"][0]["alpha"],"beta":s["per_node"][0]["beta"],"theta":s["per_node"][0]["sampled_theta"],"rng_before":s["rng_state_before_hash"],"rng_after":s["rng_state_after_hash"]} for i,s in enumerate(selections)]
 final={"schema_version":"production-synthesis-final-v2","protocol_version":prov["protocol_version"],"production_provenance_hash":TREE.removeprefix("sha256:"),"tree_id":TREE,"predecessor_protocol":prov["predecessor_protocol_version"],"predecessor_tree_id":prov["predecessor_tree_id"],"predecessor_finalization_id":prov["predecessor_finalization_id"],"root_verifier_id":root["verifier_id"],"root_admission_id":"sha256:68bbeb92fc13d04bc0839694ba43f432069703cafcc660934b133cd9de374c7d","source_root_evaluation_id":"sha256:33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e","carry_forward_certificate_id":"sha256:d13993833d0b15196e965b71f552f2ac8ce3d9d17c87dfea7a061e201e700196","root_role":"PERMISSIVE_INITIALIZATION_ROOT","root_train_h":.475,"root_survival_rate":.3,"root_mean_survival_months":5.7,"node_count":1,"evaluated_node_count":1,"pending_node_count":0,"mutation_starts":6,"mutation_results":6,"mutation_budget_max":6,"evaluation_count":1,"evaluation_budget_max":7,"committed_selection_count":6,"physical_selector_invocation_count_observed":8,"discarded_selector_invocation_count":2,"admitted_child_count":0,"final_rng_hash":FINAL_RNG,"search_state":"STOPPED_BUDGET","stop_reason":"BUDGET_EXHAUSTED","next_action":"NONE_SEARCH_TERMINATED","synthesis_outcome":OUTCOME,"validation_access_count":0,"validation_rollout_count":0,"test_access_count":0,"test_rollout_count":0,"condition_3_availability":"NOT_AVAILABLE_FROM_THIS_SYNTHESIS_RUN","official_conclusion":"The frozen fishery-synthesis-train-v2 production search terminated after the pre-registered six mutation starts without admitting a synthesized verifier hypothesis. All six V2 mutation attempts terminated at the frozen Critic V4 contract, so Refiner V6 was not reached in production."}
 no={"protocol_version":prov["protocol_version"],"tree_id":TREE,"status":"NO_ADMITTED_VERIFIER","admitted_verifier_id":None,"reason":OUTCOME,"root_is_not_learned_candidate":True,"validation_allowed":False,"test_allowed":False}
 incident_audit={"incident_id":incident["incident_id"],"incident_type":incident["incident_type"],"incident_subtype":incident["incident_subtype"],"status":resolution["status"],"stage28_original_verdict":"FAIL","disposition":resolution["disposition"],"committed_selections":6,"physical_selector_invocations_observed":8,"discarded_invocations":2,"committed_trajectory_affected":False,"runtime_record":runtime["unmeasured_compute_sources"][0]}
 failure_audit={"sequence":[x["selected_failure_seed"] for x in starts],"final_usage":usage["counts"],"unused_eligible_seeds":[1003],"unused_reason":"NORMAL_MUTATION_BUDGET_EXHAUSTION"}
 checkpoint={"status":"PASS","root_pull_matches_results":True,"rng_chain_valid":True,"physical_equals_committed_plus_discarded":True,"pending_transactions":0,"stop_cause":"MUTATION_BUDGET_EXHAUSTION"}
 values={"synthesis_final.json":final,"mutation_audit.json":{"schema_version":"v2-mutation-audit-v1","mutations":audits,"thompson":thompson},"critic_failure_funnel.json":funnel,"selector_incident_audit.json":incident_audit,"runtime_accounting.json":runtime,"failure_selection_audit.json":failure_audit,"final_checkpoint_verification.json":checkpoint,"NO_ADMITTED_VERIFIER.json":no}
 out.mkdir(parents=True,exist_ok=True)
 for name,value in values.items():
  p=out/name
  if p.exists() and read(p)!=value:raise V2FinalizationIntegrityError("conflicting finalization artifact: "+name)
  if not p.exists():atomic(p,value)
 immutable=[workspace/"GO/protocols/fishery_synthesis_train_v2.json",workspace/"GO/protocols/fishery_synthesis_train_v2_freeze.json",workspace/"GO/protocols/fishery_synthesis_train_v2_root_carry_forward.json",workspace/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/aggregate.json",workspace/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e/failure_pool.json"]
 immutable += [p for p in search.rglob("*") if p.is_file() and out not in p.parents]
 immutable += [p for r in results for p in (workspace/"GO/pm"/r["mutation_id"].removeprefix("sha256:")).rglob("*") if p.is_file()]
 immutable += [out/x for x in values]
 entries={str(p.relative_to(workspace)).replace("\\","/"):sha_file(p) for p in sorted(set(immutable))};manifest_hash=h(entries);runtime_hash=h(runtime);results_hash=h(results);identity={"protocol_version":prov["protocol_version"],"tree_id":TREE,"final_tree_state_hash":sha_file(search/"stage33/tree_snapshot.json"),"final_selector_state_hash":sha_file(search/"stage33/selector_state.json"),"final_checkpoint_hash":sha_file(search/"stage33/checkpoint.json"),"mutation_results_hash":results_hash,"incident_resolution_id":incident["incident_id"],"runtime_audit_hash":runtime_hash,"artifact_manifest_hash":manifest_hash,"synthesis_outcome":OUTCOME};fid="sha256:"+h(identity)
 marker={"protocol_version":prov["protocol_version"],"tree_id":TREE,"finalization_id":fid,"status":"FROZEN","reason":"BUDGET_EXHAUSTED","frozen_at":datetime.now(timezone.utc).isoformat(),"allow_resume":False,"allow_new_mutation":False,"allow_selector":False,"production_provenance_document_hash":h(prov)};mp=out/"PRODUCTION_SYNTHESIS_FROZEN.json"
 if mp.exists():
  old=read(mp);marker["frozen_at"]=old["frozen_at"]
  if old!=marker:raise V2FinalizationIntegrityError("conflicting freeze marker")
 else:atomic(mp,marker)
 manifest={"schema_version":"v2-production-synthesis-artifact-manifest-v1","entries":entries,"v2_production_synthesis_final_manifest_hash":manifest_hash,"finalization_id":fid,"supplemental":{"freeze_marker_sha256":sha_file(mp)}};ap=out/"artifact_manifest.json"
 if ap.exists() and read(ap)!=manifest:raise V2FinalizationIntegrityError("conflicting finalization manifest")
 if not ap.exists():atomic(ap,manifest)
 return {"finalization_id":fid,"manifest_hash":manifest_hash,"final":final,"funnel":funnel,"runtime":runtime,"marker":marker,"audit":audits}
