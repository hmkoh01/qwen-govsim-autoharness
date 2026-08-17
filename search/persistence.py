from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from GO.critic.evidence_schemas import canonical_json

from .thompson import ThompsonNodeSelector
from .tree import HypothesisTree


def persist_search(root:Path,tree:HypothesisTree,selector:ThompsonNodeSelector)->Path:
    root.mkdir(parents=True,exist_ok=True)
    snapshot=tree.snapshot();snapshot["selection_count"]=len(selector.decisions)
    (root/"tree_snapshot.json").write_text(canonical_json(snapshot),encoding="utf-8")
    (root/"search_config.json").write_text(canonical_json(selector.config),encoding="utf-8")
    (root/"selector_state.json").write_text(canonical_json(selector.checkpoint()),encoding="utf-8")
    def append_new(path:Path,records:list[str])->None:
        existing=path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        if existing!=records[:len(existing)]:raise ValueError("append-only search log integrity failure")
        if len(records)>len(existing):
            with path.open("a",encoding="utf-8",newline="") as handle:
                handle.write("".join(value+"\n" for value in records[len(existing):]))
        elif not path.exists():path.touch()
    append_new(root/"mutation_attempts.jsonl",[canonical_json(asdict(x)) for x in tree.mutation_attempts])
    append_new(root/"evaluations.jsonl",[canonical_json(asdict(x)) for x in tree.evaluations])
    append_new(root/"selection_log.jsonl",[canonical_json(x.to_dict()) for x in selector.decisions if x is not None])
    return root
