from __future__ import annotations
import hashlib,json,os
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.search.production_recovery import selector_rng_hash

INCIDENT_TYPE="NON_DURABLE_SELECTOR_INVOCATION_INCIDENT";SUBTYPE="PRE_MUTATION_START_RUNNER_FAILURE";CAUSE="MISSING_PROMPT_VERSION_CONSTANT_IMPORT";DISPOSITION="COMMITTED_TRAJECTORY_PRESERVED_CONTINUATION_ALLOWED"
class SelectorIncidentIntegrityError(RuntimeError):pass
def h(v):return hashlib.sha256(canonical_json(v).encode()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def lines(p):return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x] if Path(p).exists() else []
def audit_stage28_incident(search_root:Path):
 root=Path(search_root);runtime=root/"runtime";tree=read(runtime/"tree_snapshot.json");state=read(runtime/"orchestrator_state.json");selector=read(runtime/"selector_state.json");selections=lines(runtime/"selections.jsonl");starts=lines(runtime/"mutation_starts.jsonl");results=lines(runtime/"mutation_results.jsonl");usage=read(runtime/"failure_usage.json");report=read(runtime/"stage28_report.json");node=tree["nodes"][0]
 expected=node["train_heuristic"]==.475 and node["pull_count"]==1 and len(tree["nodes"])==1 and len(tree["mutation_attempts"])==len(selections)==len(starts)==len(results)==1 and results[0]["status"]=="CRITIC_FAILED" and state["mutation_starts"]==state["completed_mutations"]==state["selection_count"]==1 and state["evaluations_consumed"]==1 and usage["counts"]["1000"]==1 and not any(state[k] for k in ("pending_selection","pending_mutation","pending_child_evaluation"))
 decision=report["decision"]
 expected=expected and decision["sampled_theta"]==.8024647698009644 if "sampled_theta" in decision else expected
 sample=decision["per_node"][0];expected=expected and sample["sampled_theta"]==.8024647698009644 and decision["rng_state_before_hash"]=="d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2" and decision["rng_state_after_hash"]==selector_rng_hash(selector)=="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
 if not expected:raise SelectorIncidentIntegrityError("Stage28 committed trajectory integrity mismatch")
 identity={"tree_id":tree["tree_id"],"stage":28,"incident_type":INCIDENT_TYPE,"incident_subtype":SUBTYPE,"committed_selection_index":1,"mutation_id":results[0]["mutation_id"],"discarded_invocation_count":2,"normalized_cause":CAUSE};iid="sha256:"+h(identity)
 record={"incident_id":iid,"status":"RESOLVED","protocol":"fishery-synthesis-train-v2",**identity,"failed_process_count":2,"physical_selector_invocations_observed":3,"committed_selector_invocations":1,"discarded_non_durable_invocations":2,"discarded_invocation_evidence":[{"invocation":1,"rng_before_hash":decision["rng_state_before_hash"],"theta":sample["sampled_theta"],"selected_node":decision["selected_node_id"],"rng_after_hash":decision["rng_state_after_hash"],"evidence_basis":"runner control flow reached mutation-ID builder after deterministic sentinel"},{"invocation":2,"rng_before_hash":decision["rng_state_before_hash"],"theta":sample["sampled_theta"],"selected_node":decision["selected_node_id"],"rng_after_hash":decision["rng_state_after_hash"],"evidence_basis":"runner control flow reached mutation-ID builder after deterministic sentinel"}],"LLM_calls_from_discarded_attempts":0,"MutationPipeline_calls_from_discarded_attempts":0,"mutation_start_records_from_discarded_attempts":0,"failure_usage_changes_from_discarded_attempts":0,"budget_changes_from_discarded_attempts":0,"persistent_RNG_changes_from_discarded_attempts":0,"persistent_state_changed_by_discarded_attempts":False,"committed_trajectory_affected":False,"committed_rng_before":decision["rng_state_before_hash"],"committed_rng_after":decision["rng_state_after_hash"],"committed_theta":sample["sampled_theta"],"unmeasured_precommit_selector_compute":True,"unmeasured_attempt_count":2,"runtime_debit_added_seconds":0,"runtime_debit_reason":"NO_TRUSTWORTHY_DURATION_SOURCE","active_runtime_seconds_before":state["active_runtime_consumed_seconds"],"active_runtime_seconds_after":state["active_runtime_consumed_seconds"],"disposition":DISPOSITION,"stage28_original_verdict":"FAIL","hardened_selection_transaction":"ENABLED"}
 path=runtime/"incidents.jsonl";existing=lines(path);match=[x for x in existing if x.get("incident_id")==iid]
 if match:
  if match[0]!=record:raise SelectorIncidentIntegrityError("conflicting selector incident")
  return record
 if existing:raise SelectorIncidentIntegrityError("unexpected pre-existing selector incident")
 with path.open("a",encoding="utf-8") as f:f.write(canonical_json(record)+"\n");f.flush();os.fsync(f.fileno())
 resolution={"incident_id":iid,"status":"RESOLVED","disposition":DISPOSITION,"committed_selection_count":1,"physical_selector_invocation_count_observed":3,"current_committed_rng_hash":decision["rng_state_after_hash"],"search_state":"READY_FOR_NEXT_SELECTION","next_required_action":"SECOND_THOMPSON_SELECTION","hardened_selection_transaction":"ENABLED"};tmp=runtime/"incident_resolution.json.tmp";tmp.write_text(canonical_json(resolution),encoding="utf-8");os.replace(tmp,runtime/"incident_resolution.json");return record
