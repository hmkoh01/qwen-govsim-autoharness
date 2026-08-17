from __future__ import annotations
import hashlib,json,os
from dataclasses import asdict
from pathlib import Path
from typing import Any
from GO.critic.evidence_schemas import canonical_json
from GO.mutation import EvaluationArtifactRef,MutationStatus,VerifierArtifact
from .orchestrator_schemas import *
from .schemas import EvaluationStatus
from .thompson import NoEligibleHypothesisError,ThompsonNodeSelector
from .tree import HypothesisTree
from .finalization import SearchAlreadyFinalizedError

class SearchOrchestrator:
 def __init__(self,*,provenance,tree,selector,mutator,evaluator,budget,artifact_path,synthetic_or_legacy_test_mode=False):
  provenance.validate(synthetic_or_legacy_test_mode=synthetic_or_legacy_test_mode)
  if tree.tree_id!=provenance.tree_id():raise SearchProvenanceError("tree ID does not match provenance")
  self.provenance,self.tree,self.selector,self.mutator,self.evaluator,self.budget=provenance,tree,selector,mutator,evaluator,budget
  self.artifact_path=Path(artifact_path);self.state=SearchState.INITIALIZED.value;self.stop_reason=None
  if (self.artifact_path/"finalization/PRODUCTION_SYNTHESIS_FROZEN.json").exists():
   raise SearchAlreadyFinalizedError("production synthesis tree is frozen")
  self.steps=[];self.selection_journal=[];self.mutation_starts=[];self.mutation_results=[]
  self.mutation_starts_count=self.completed_mutations=self.evaluations_started=self.evaluations_completed=0
  self.pending_selection=None;self.step_index=0;self.checkpoint()
 def _atomic(self,name,value):
  self.artifact_path.mkdir(parents=True,exist_ok=True);tmp=self.artifact_path/(name+".tmp");tmp.write_text(canonical_json(value),encoding="utf-8");os.replace(tmp,self.artifact_path/name)
 def _append(self,name,items):
  path=self.artifact_path/name;existing=path.read_text(encoding="utf-8").splitlines() if path.exists() else [];records=[canonical_json(x) for x in items]
  if existing!=records[:len(existing)]:raise SearchCheckpointIntegrityError("append log prefix mismatch")
  if len(records)>len(existing):
   with path.open("a",encoding="utf-8") as f:f.write("".join(x+"\n" for x in records[len(existing):]))
  elif not path.exists():path.touch()
 def _state_value(self):return {"state":self.state,"stop_reason":self.stop_reason,"step_index":self.step_index,"mutation_starts":self.mutation_starts_count,"completed_mutations":self.completed_mutations,"evaluations_started":self.evaluations_started,"evaluations_completed":self.evaluations_completed,"pending_selection":self.pending_selection}
 def checkpoint(self):
  self._atomic("provenance.json",self.provenance.to_dict());self._atomic("tree_snapshot.json",self.tree.snapshot());self._atomic("selector_state.json",self.selector.checkpoint());self._atomic("orchestrator_state.json",self._state_value())
  self._append("selections.jsonl",self.selection_journal);self._append("mutation_starts.jsonl",self.mutation_starts);self._append("mutation_results.jsonl",self.mutation_results);self._append("evaluations.jsonl",[asdict(x) for x in self.tree.evaluations]);self._append("steps.jsonl",[x.to_dict() for x in self.steps])
  manifest=self._manifest();self._atomic("checkpoint.json",manifest);return manifest
 def _manifest(self):
  return {"tree_state_hash":self.tree.state_hash(),"selector_state_hash":hashlib.sha256(canonical_json(self.selector.checkpoint()).encode()).hexdigest(),"orchestrator_state_hash":hashlib.sha256(canonical_json(self._state_value()).encode()).hexdigest(),"selection_log_length":len(self.selection_journal),"mutation_start_log_length":len(self.mutation_starts),"mutation_result_log_length":len(self.mutation_results),"evaluation_log_length":len(self.tree.evaluations)}
 def validate_checkpoint(self):
  saved=json.loads((self.artifact_path/"checkpoint.json").read_text());current=self._manifest()
  if saved!=current:raise SearchCheckpointIntegrityError("checkpoint hash/length mismatch")
 def resume(self):
  self.validate_checkpoint()
  if self.pending_selection and self.pending_selection.get("status")=="MUTATION_STARTED":
   self._stop(OrchestratorStopReason.NEEDS_RECOVERY);self.checkpoint()
  return self.state
 def _evaluate(self,node):
  self.evaluations_started+=1
  try:value=self.evaluator.evaluate(node.verifier_id,node.source_artifact_ref,split="train")
  except Exception:
   self.tree.record_train_evaluation(node.node_id,f"evaluation-error-{self.evaluations_started}",None,num_episodes=None,survival_rate=None,mean_survival_months=None,verifier_failure_rate=None,status=EvaluationStatus.EVALUATION_ERROR.value);return None
  if value.verifier_id!=node.verifier_id or value.split!="train" or value.train_seed_manifest_hash!=self.provenance.train_seed_manifest_hash or value.evaluation_protocol_hash!=self.provenance.evaluation_protocol_hash:raise SearchEvaluationIntegrityError("train evaluation identity mismatch")
  self.tree.record_train_evaluation(node.node_id,value.evaluation_id,value.heuristic,num_episodes=value.num_episodes,survival_rate=value.survival_rate,mean_survival_months=value.mean_survival_months,verifier_failure_rate=value.verifier_failure_rate);self.evaluations_completed+=1;return value
 def initialize(self):
  root=self.tree.get_node(self.tree.root_node_id)
  if root.evaluation_status==EvaluationStatus.PENDING_EVALUATION.value:
   if self.evaluations_started>=self.budget.max_evaluations:self._stop(OrchestratorStopReason.BUDGET_EXHAUSTED)
   else:self._evaluate(root)
  self.state=SearchState.READY.value
  if self.tree.search_stop_reason():self._stop(OrchestratorStopReason.HEURISTIC_ONE)
  elif not self.tree.eligible_nodes():self._stop(OrchestratorStopReason.NO_ELIGIBLE_NODES)
  self.checkpoint()
 def _stop(self,reason):self.stop_reason=reason.value;self.state={OrchestratorStopReason.HEURISTIC_ONE:SearchState.STOPPED_HEURISTIC_ONE.value,OrchestratorStopReason.BUDGET_EXHAUSTED:SearchState.STOPPED_BUDGET.value,OrchestratorStopReason.MANUAL:SearchState.STOPPED_MANUAL.value}.get(reason,SearchState.FAILED.value)
 def step(self,*,crash_at=None):
  if self.state==SearchState.INITIALIZED.value:self.initialize()
  before=self.state;tree_before=self.tree.state_hash();self.step_index+=1;mutation_calls=evaluation_calls=0
  if self.stop_reason:return self._step_result(before,tree_before,None,None,None,None,None,False,False,False,None,None,0,0)
  if self.mutation_starts_count>=self.budget.max_mutation_starts or self.evaluations_started>=self.budget.max_evaluations:self._stop(OrchestratorStopReason.BUDGET_EXHAUSTED);self.checkpoint();return self._step_result(before,tree_before,None,None,None,None,None,False,False,False,None,None,0,0)
  if self.pending_selection is None:
   try:decision=self.selector.select(self.tree)
   except NoEligibleHypothesisError:self._stop(OrchestratorStopReason.NO_ELIGIBLE_NODES);return self._step_result(before,tree_before,None,None,None,None,None,False,False,False,None,None,0,0)
   self.pending_selection={"selection_index":decision.selection_index,"selected_parent_node_id":decision.selected_node_id,"status":"PENDING_MUTATION","decision":decision.to_dict()};self.selection_journal.append({**self.pending_selection,"event":"SELECTION_RECORDED"});self.state=SearchState.SELECTION_RECORDED.value;self.checkpoint()
   if crash_at=="after_selection":raise SimulatedSearchCrash()
  pending=self.pending_selection
  if pending["status"]=="MUTATION_STARTED":self._stop(OrchestratorStopReason.NEEDS_RECOVERY);self.checkpoint();return self._step_result(before,tree_before,pending["selection_index"],pending["selected_parent_node_id"],None,None,None,False,False,False,None,None,0,0)
  parent=self.tree.get_node(pending["selected_parent_node_id"]);self.mutation_starts_count+=1;self.state=SearchState.MUTATION_STARTED.value;pending["status"]="MUTATION_STARTED";self.mutation_starts.append({"selection_index":pending["selection_index"],"parent_node_id":parent.node_id,"sequence":len(self.mutation_starts)+1});self.checkpoint()
  if crash_at=="after_mutation_start":raise SimulatedSearchCrash()
  artifact=VerifierArtifact(parent.verifier_id,"",parent.source_artifact_ref,parent.parent_node_id,"tree_admitted","tree_admitted",{"tree_id":self.tree.tree_id})
  ref=EvaluationArtifactRef(parent.train_evaluation_id or "synthetic", "synthetic_failure_ref","train",True,"synthetic_failure",12,True,None)
  try:result=self.mutator.mutate(artifact,ref,0);mutation_calls=1
  except Exception:self._stop(OrchestratorStopReason.PIPELINE_ERROR);self.checkpoint();return self._step_result(before,tree_before,pending["selection_index"],parent.node_id,None,"PIPELINE_ERROR",None,False,False,False,None,None,1,0)
  self.completed_mutations+=1;record=self.tree.record_mutation_result(parent.node_id,result);self.mutation_results.append(result.to_dict());pending["status"]="COMPLETED";self.selection_journal.append({"event":"SELECTION_COMPLETED","selection_index":pending["selection_index"],"selected_parent_node_id":parent.node_id,"status":"COMPLETED"});self.pending_selection=None
  if result.status==MutationStatus.PIPELINE_ERROR.value:self._stop(OrchestratorStopReason.PIPELINE_ERROR)
  evaluation=None
  if record.created_new_node:
   child=self.tree.get_node(result.child_verifier_id);self.state=SearchState.CHILD_EVALUATING.value
   try:evaluation=self._evaluate(child)
   except SearchEvaluationIntegrityError:
    self.state=SearchState.FAILED.value;self.stop_reason=OrchestratorStopReason.PIPELINE_ERROR.value;self.checkpoint();raise
   evaluation_calls=1;self.state=SearchState.CHILD_EVALUATED.value
   if self.tree.search_stop_reason():self._stop(OrchestratorStopReason.HEURISTIC_ONE)
  self.checkpoint();return self._step_result(before,tree_before,record.sequence and pending["selection_index"],parent.node_id,result.mutation_id,result.status,result.child_verifier_id,record.created_new_node,record.duplicate_existing_node,result.mutation_is_noop,getattr(evaluation,"evaluation_id",None),getattr(evaluation,"heuristic",None),mutation_calls,evaluation_calls)
 def _step_result(self,before,tree_before,sel,parent,mid,mstatus,child,created,duplicate,noop,eid,h,mc,ec):
  value=SearchStepResult(self.step_index,before,self.state,tree_before,self.tree.state_hash(),sel,parent,mid,mstatus,child,created,duplicate,noop,eid,h,self.stop_reason,mc,ec,str(self.artifact_path));self.steps.append(value);self.checkpoint();return value
 def run(self,max_steps):
  if self.state==SearchState.INITIALIZED.value:self.initialize()
  while not self.stop_reason and len(self.steps)<max_steps:self.step()
  if not self.stop_reason:self._stop(OrchestratorStopReason.MANUAL)
  self.checkpoint();evaluated=self.tree.eligible_nodes();best=sorted(evaluated,key=lambda n:(-float(n.train_heuristic),n.node_id))[0] if evaluated else None;perfect=next((n.node_id for n in evaluated if n.train_heuristic==1),None)
  return SearchRunResult(self.tree.tree_id,self.state,self.stop_reason,len(self.steps),self.mutation_starts_count,self.completed_mutations,self.evaluations_started,self.evaluations_completed,len(self.tree.nodes),len(evaluated),best.node_id if best else None,best.train_heuristic if best else None,perfect,self.tree.state_hash(),str(self.artifact_path))
