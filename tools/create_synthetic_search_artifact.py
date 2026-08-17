from __future__ import annotations

import hashlib
import sys
from pathlib import Path

WORKSPACE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(WORKSPACE/"govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()

from GO.critic.evidence_schemas import canonical_json
from GO.mutation import MutationResult, MutationStatus
from GO.search import HypothesisTree, ThompsonNodeSelector, persist_search

def mutation(mid,parent,child=None,status=MutationStatus.SUCCESS.value,admitted=True):
    return MutationResult(mid,status,None,None,None,parent,child,False,"synthetic-evaluation",0,"synthetic-bundle",
        None,None,None,status==MutationStatus.SUCCESS.value,None,admitted,0,0,0,0.0,f"synthetic/{mid}")


def evaluate(tree,node,value):
    tree.record_train_evaluation(node,f"synthetic-eval-{node}",value,num_episodes=10,survival_rate=value,
        mean_survival_months=12*value,verifier_failure_rate=0.0)


def main():
    config={"selector":"thompson","heuristic_weight":1.0,"rng_seed":0,"data":"synthetic-only"}
    config_hash=hashlib.sha256(canonical_json(config).encode()).hexdigest()
    tree=HypothesisTree("synthetic_stage13_tree",config_hash);tree.create_root("synthetic-root","synthetic/root.py");evaluate(tree,"synthetic-root",.2)
    tree.record_mutation_result("synthetic-root",mutation("synthetic-mutation-A","synthetic-root","synthetic-A"));evaluate(tree,"synthetic-A",.6)
    tree.record_mutation_result("synthetic-root",mutation("synthetic-mutation-B","synthetic-root","synthetic-B"));evaluate(tree,"synthetic-B",.4)
    tree.record_mutation_result("synthetic-A",mutation("synthetic-mutation-C","synthetic-A","synthetic-C"));evaluate(tree,"synthetic-C",.75)
    tree.record_mutation_result("synthetic-A",mutation("synthetic-failed","synthetic-A",None,MutationStatus.STATIC_VALIDATION_FAILED.value,False))
    selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0)
    for _ in range(4):selector.select(tree)
    persist_search(WORKSPACE/"GO"/"outputs"/"search"/tree.tree_id,tree,selector)
    print(tree.state_hash())


if __name__=="__main__":main()
