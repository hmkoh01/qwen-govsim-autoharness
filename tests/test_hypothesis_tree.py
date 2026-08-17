from __future__ import annotations

import pytest

from GO.mutation import MutationResult, MutationStatus
from GO.search import EvaluationIntegrityError, EvaluationStatus, HypothesisTree, TreeIntegrityError


def result(mid,parent,*,status="SUCCESS",child=None,admitted=True,noop=False):
    return MutationResult(mid,status,None,None,None,parent,child,noop,"eval",1000,"bundle",None,None,None,
        True if status=="SUCCESS" else False,None,admitted,0,0,0,0.0,f"artifacts/{mid}")


def evaluate(tree,node,h,eid=None):
    return tree.record_train_evaluation(node,eid or f"eval-{node}",h,num_episodes=10,survival_rate=h,
        mean_survival_months=12*h,verifier_failure_rate=0.0)


def test_duplicate_noop_failed_and_pending_child_semantics():
    tree=HypothesisTree("tree","config");root=tree.create_root("root","root.py");evaluate(tree,"root",.2)
    first=tree.record_mutation_result("root",result("m1","root",child="X"))
    assert first.created_new_node and len(tree.nodes)==2 and tree.get_node("X").evaluation_status==EvaluationStatus.PENDING_EVALUATION.value
    assert [n.node_id for n in tree.eligible_nodes()]==["root"]
    second=tree.record_mutation_result("root",result("m2","root",child="X"))
    assert second.duplicate_existing_node and len(tree.nodes)==2
    tree.record_mutation_result("root",result("m3","root",child="root",noop=True))
    tree.record_mutation_result("root",result("m4","root",status=MutationStatus.STATIC_VALIDATION_FAILED.value,child="bad",admitted=False))
    assert tree.get_node("root").pull_count==4 and tree.get_node("root").child_node_ids==["X"]
    evaluate(tree,"X",.4);assert [n.node_id for n in tree.eligible_nodes()]==["X","root"]
    tree.validate_invariants()


def test_mutation_idempotency_and_integrity():
    tree=HypothesisTree("tree","config");tree.create_root("root","root.py")
    value=result("m1","root",status=MutationStatus.CRITIC_FAILED.value,admitted=False)
    assert tree.record_mutation_result("root",value)==tree.record_mutation_result("root",value)
    assert tree.get_node("root").pull_count==1
    with pytest.raises(TreeIntegrityError):tree.record_mutation_result("root",result("m1","root",status=MutationStatus.REFINER_FAILED.value,admitted=False))


def test_train_evaluation_is_immutable_but_exact_replay_is_idempotent():
    tree=HypothesisTree("tree","config");tree.create_root("root","root.py")
    first=evaluate(tree,"root",.6,"eval_A");assert evaluate(tree,"root",.6,"eval_A")==first
    with pytest.raises(EvaluationIntegrityError):evaluate(tree,"root",.9,"eval_B")


def test_synthetic_multilevel_tree_invariants():
    tree=HypothesisTree("tree","config");tree.create_root("root","root.py");evaluate(tree,"root",.2)
    tree.record_mutation_result("root",result("mA","root",child="A"));evaluate(tree,"A",.6)
    tree.record_mutation_result("root",result("mB","root",child="B"));evaluate(tree,"B",.4)
    tree.record_mutation_result("A",result("mC","A",child="C"));evaluate(tree,"C",.75)
    tree.record_mutation_result("A",result("mFail","A",status=MutationStatus.CRITIC_FAILED.value,admitted=False))
    assert tree.get_node("C").depth==2 and tree.get_node("A").pull_count==2
    assert len(tree.nodes)==4 and len(tree.mutation_attempts)==4
    assert tree.state_hash()==tree.state_hash();tree.validate_invariants()
