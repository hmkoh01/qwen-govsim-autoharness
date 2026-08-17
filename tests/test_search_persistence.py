from __future__ import annotations

import json

from GO.search import HypothesisTree, ThompsonNodeSelector, persist_search


def test_synthetic_search_persistence(tmp_path):
    tree=HypothesisTree("synthetic-tree","config-hash");tree.create_root("root","root.py")
    tree.record_train_evaluation("root","eval-root",.3,num_episodes=10,survival_rate=.3,mean_survival_months=3.6,verifier_failure_rate=0)
    selector=ThompsonNodeSelector(rng_seed=0);selector.select(tree)
    root=persist_search(tmp_path/"search"/tree.tree_id,tree,selector)
    expected={"tree_snapshot.json","selection_log.jsonl","mutation_attempts.jsonl","evaluations.jsonl","selector_state.json","search_config.json"}
    assert {x.name for x in root.iterdir()}==expected
    assert json.loads((root/"tree_snapshot.json").read_text())["tree_id"]=="synthetic-tree"
    assert json.loads((root/"selector_state.json").read_text())["format"]=="python-random-state-v1"
