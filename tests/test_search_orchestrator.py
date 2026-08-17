from __future__ import annotations
import dataclasses
import pytest
from GO.mutation import MutationResult,MutationStatus
from GO.search import *

def provenance(**changes):
 values=dict(root_verifier_id="root",train_seed_manifest_hash="a"*64,evaluation_protocol_hash="b"*64,context_schema_version="verifier-context-v2",static_validator_version="generated-verifier-static-v2-context-v2",sandbox_profile="admission",sandbox_config_hash="c"*64,acting_model_id="qwen",acting_model_digest="d"*64,acting_model_config_hash="e"*64,critic_model_id="qwen",critic_model_digest="f"*64,critic_config_hash="1"*64,critic_prompt_version="critic-v3",refiner_model_id="qwen",refiner_model_digest="2"*64,refiner_config_hash="3"*64,refiner_prompt_version="refiner-v5",mutation_config_hash="4"*64,selector_type="thompson",selector_config_hash="5"*64,heuristic_weight=1.0,heuristic_definition_version="survival-centered-v1",baseline_manifest_hash="855f0703776a4407c8121a3a20432e5d2922636e8611b0fbb2361965eeb7720a");values.update(changes);return SearchProvenance(**values)
def evaluation(vid,h,*,split="train",seed="a"*64,protocol="b"*64):return TrainEvaluationResult("eval-"+vid,vid,split,10,h,12*h,h,0,seed,protocol)
def mutation(mid,status="SUCCESS",child=None,noop=False,admitted=True):return MutationResult(mid,status,None,None,None,"$SELECTED",child,noop,"eval",0,"bundle",None,None,None,True if status=="SUCCESS" else False,None,admitted,0,0,0,0,f"fake/{mid}")
def make_orchestrator(tmp_path,mutations,evals,budget=SearchBudget(10,10),sampler=lambda a,b:.5):
 p=provenance();tree=HypothesisTree(p.tree_id(),p.selector_config_hash);tree.create_root("root","root.py")
 mut=FakeMutationPipeline(mutations);ev=FakeTrainEvaluator(evals);sel=ThompsonNodeSelector(rng_seed=0,beta_sampler=sampler)
 orch=SearchOrchestrator(provenance=p,tree=tree,selector=sel,mutator=mut,evaluator=ev,budget=budget,artifact_path=tmp_path/p.tree_id().removeprefix("sha256:"),synthetic_or_legacy_test_mode=True)
 return orch,mut,ev,sel

def test_provenance_tree_id_sensitivity_and_mutable_state_independence():
 p=provenance();base=p.tree_id()
 for key,value in [("context_schema_version","v1"),("static_validator_version","changed"),("sandbox_config_hash","9"*64),("train_seed_manifest_hash","8"*64),("acting_model_digest","7"*64)]:assert dataclasses.replace(p,**{key:value}).tree_id()!=base
 tree=HypothesisTree(base,"x");tree.create_root("root","r");before=tree.tree_id;tree.record_train_evaluation("root","e",.2,num_episodes=1,survival_rate=.2,mean_survival_months=2.4,verifier_failure_rate=0);assert tree.tree_id==before and tree.state_hash()
 with pytest.raises(SearchProvenanceError):dataclasses.replace(p,context_schema_version="v1").validate()

def test_root_child_failed_noop_duplicate_and_perfect(tmp_path):
 orch,mut,ev,sel=make_orchestrator(tmp_path,[mutation("mA",child="A"),mutation("mf",MutationStatus.STATIC_VALIDATION_FAILED.value,admitted=False),mutation("mB",child="B"),mutation("mn",child="A",noop=True),mutation("md",child="A")],{"root":evaluation("root",.2),"A":evaluation("A",.6),"B":evaluation("B",.4)})
 orch.initialize();assert orch.tree.get_node("root").train_heuristic==.2
 a=orch.step();assert a.child_created and a.child_heuristic==.6
 failed=orch.step();assert not failed.child_created and failed.evaluation_calls==0
 b=orch.step();assert b.child_created and b.child_heuristic==.4
 noop=orch.step();assert noop.child_noop and noop.evaluation_calls==0
 duplicate=orch.step();assert duplicate.child_duplicate and duplicate.evaluation_calls==0 and len(orch.tree.nodes)==3
 perfect,_,_,perfect_sel=make_orchestrator(tmp_path/"perfect",[mutation("mc",child="C")],{"root":evaluation("root",.3),"C":evaluation("C",1.0)})
 result=perfect.step();assert result.stop_reason=="HEURISTIC_ONE" and len(perfect_sel.decisions)==1

def test_evaluation_error_and_integrity_failure(tmp_path):
 recover,_,_,_=make_orchestrator(tmp_path,[mutation("mx",child="X"),mutation("mf",MutationStatus.STATIC_VALIDATION_FAILED.value,admitted=False)],{"root":evaluation("root",.2),"X":RuntimeError("runner")})
 step=recover.step();assert recover.tree.get_node("X").evaluation_status=="EVALUATION_ERROR" and recover.tree.get_node("X") not in recover.tree.eligible_nodes();recover.step()
 bad,mut,ev,sel=make_orchestrator(tmp_path/"bad",[mutation("my",child="Y")],{"root":evaluation("root",.2),"Y":evaluation("WRONG",.4)})
 with pytest.raises(SearchEvaluationIntegrityError):bad.step()
 assert len(mut.calls)==1 and len(sel.decisions)==1

def test_dangling_resume_and_started_needs_recovery(tmp_path):
 pre,mut,ev,sel=make_orchestrator(tmp_path,[mutation("m",child="A")],{"root":evaluation("root",.2),"A":evaluation("A",.3)})
 with pytest.raises(SimulatedSearchCrash):pre.step(crash_at="after_selection")
 decisions=len(sel.decisions);assert pre.resume()=="SELECTION_RECORDED";res=pre.step();assert len(sel.decisions)==decisions and res.selection_decision_index==1 and len(mut.calls)==1
 started,mut2,_,sel2=make_orchestrator(tmp_path/"started",[mutation("m")],{"root":evaluation("root",.2)})
 with pytest.raises(SimulatedSearchCrash):started.step(crash_at="after_mutation_start")
 assert started.resume()=="FAILED" and started.stop_reason=="NEEDS_RECOVERY" and len(mut2.calls)==0 and len(sel2.decisions)==1

def test_budget_preflight_and_run_reporting(tmp_path):
 orch,mut,ev,sel=make_orchestrator(tmp_path,[mutation("m1",MutationStatus.STATIC_VALIDATION_FAILED.value,admitted=False),mutation("m2",MutationStatus.STATIC_VALIDATION_FAILED.value,admitted=False),mutation("m3")],{"root":evaluation("root",.4)},SearchBudget(2,3))
 run=orch.run(10);assert run.stop_reason=="BUDGET_EXHAUSTED" and len(mut.calls)==2 and len(sel.decisions)==2 and run.best_train_node_id=="root"

def test_checkpoint_integrity_and_evaluation_identity_dimensions(tmp_path):
 orch,_,_,_=make_orchestrator(tmp_path,[mutation("m",MutationStatus.STATIC_VALIDATION_FAILED.value,admitted=False)],{"root":evaluation("root",.2)})
 orch.initialize();orch.validate_checkpoint();orch.tree.get_node("root").pull_count=99
 with pytest.raises(SearchCheckpointIntegrityError):orch.validate_checkpoint()
 for bad in (evaluation("Y",.4,split="validation"),evaluation("Y",.4,seed="9"*64),evaluation("Y",.4,protocol="8"*64)):
  candidate,_,_,_=make_orchestrator(tmp_path/(bad.split+bad.train_seed_manifest_hash[:2]+bad.evaluation_protocol_hash[:2]),[mutation("x",child="Y")],{"root":evaluation("root",.2),"Y":bad})
  with pytest.raises(SearchEvaluationIntegrityError):candidate.step()
  assert candidate.state=="FAILED"
