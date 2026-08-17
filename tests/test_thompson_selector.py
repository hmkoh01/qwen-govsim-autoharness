from __future__ import annotations

import pytest

from GO.mutation import MutationResult
from GO.search import HypothesisTree, SearchConvergedError, ThompsonNodeSelector, thompson_parameters


def tree_with(values):
    tree=HypothesisTree("tree","config");ids=list(values);tree.create_root(ids[0],ids[0]+".py")
    for index,node_id in enumerate(ids[1:],1):
        result=MutationResult(f"m{index}","SUCCESS",None,None,None,ids[0],node_id,False,"eval",1,"b",None,None,None,True,None,True,0,0,0,0,"a")
        tree.record_mutation_result(ids[0],result)
    for node_id,h in values.items():tree.record_train_evaluation(node_id,"eval-"+node_id,h,num_episodes=10,survival_rate=h,mean_survival_months=12*h,verifier_failure_rate=0)
    return tree


def test_exact_parameters_and_validation():
    assert thompson_parameters(.6,3)==pytest.approx((1.6,4.4))
    assert thompson_parameters(0,0)==(1,2) and thompson_parameters(1,0)==(2,1)
    for args in ((-1,0),(1.1,0),(.5,-1),(.5,0,0)):
        with pytest.raises(ValueError):thompson_parameters(*args)


def test_zero_is_selectable_and_perfect_stops():
    zero=tree_with({"zero":0});assert ThompsonNodeSelector().select(zero).selected_node_id=="zero"
    perfect=tree_with({"perfect":1})
    with pytest.raises(SearchConvergedError):ThompsonNodeSelector().select(perfect)


def test_canonical_order_and_equal_sample_tie_break():
    tree=tree_with({"z":.5,"a":.5})
    decision=ThompsonNodeSelector(beta_sampler=lambda a,b:.25).select(tree)
    assert decision.eligible_node_ids==("a","z") and decision.selected_node_id=="a"


def counts(tree,draws=5000):
    selector=ThompsonNodeSelector(rng_seed=0);out={node.node_id:0 for node in tree.eligible_nodes()}
    for _ in range(draws):out[selector.select(tree).selected_node_id]+=1
    return out


def test_monte_carlo_exploitation_and_pull_penalty():
    exploit_tree=tree_with({"high":.8,"low":.2})
    # Equalize mutation pull count: creating low cost high one pull, so give low one failed pull.
    r=MutationResult("equalize", "CRITIC_FAILED", "critic", None, None, "low", None, False, "e", 1, None,
        None, None, None, None, None, False, 0, 0, 0, 0, "a")
    exploit_tree.record_mutation_result("low",r)
    exploit=counts(exploit_tree);assert exploit["high"]>exploit["low"]
    penalty=tree_with({"A":.7,"B":.7});penalty.get_node("B").pull_count=20;penalty.get_node("B").selected_for_refinement_count=20
    # Synthetic attempt records make the tree's pull-count invariant explicit.
    base=penalty.mutation_attempts[0]
    penalty.mutation_attempts=[]
    import dataclasses
    for i in range(20):penalty.mutation_attempts.append(dataclasses.replace(base,sequence=i+1,mutation_id=f"p{i}",parent_node_id="B"))
    penalty.get_node("A").pull_count=penalty.get_node("A").selected_for_refinement_count=0
    penalty.validate_invariants();observed=counts(penalty);assert observed["A"]>observed["B"]


def test_explore_exploit_both_arms_and_rng_resume():
    trade=tree_with({"A":.9,"B":.55})
    # Build 30 unique completed pulls against A.
    from GO.mutation import MutationStatus
    for i in range(30):
        r=MutationResult(f"pull{i}",MutationStatus.CRITIC_FAILED.value,"critic",None,None,"A",None,False,"e",1,None,None,None,None,None,None,False,0,0,0,0,"a")
        trade.record_mutation_result("A",r)
    observed=counts(trade,10000);assert observed["A"]>0 and observed["B"]>0
    selector=ThompsonNodeSelector(rng_seed=0)
    for _ in range(3):selector.select(trade)
    checkpoint=selector.checkpoint();fourth=selector.select(trade)
    resumed=ThompsonNodeSelector(rng_seed=0);resumed.restore(checkpoint);after=resumed.select(trade)
    assert fourth.selected_node_id==after.selected_node_id
    assert [x.sampled_theta for x in fourth.per_node]==[x.sampled_theta for x in after.per_node]
