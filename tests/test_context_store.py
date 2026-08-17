from __future__ import annotations

import json

import pytest

from GO.critic import ContextHashCollisionError, ContextStore, EvidenceIntegrityError
from GO.tests.test_verifier_context import make_context


def test_context_store_round_trip_dedup_and_hash_integrity(tmp_path):
    store = ContextStore(tmp_path / "contexts")
    context = make_context()
    digest = store.put(context)
    assert store.put(context) == digest
    assert len(list((tmp_path / "contexts").glob("*.json"))) == 1
    assert store.get(digest) == context
    path = tmp_path / "contexts" / f"{digest}.json"
    path.write_text('{"different":"content"}', encoding="utf-8")
    with pytest.raises(ContextHashCollisionError):
        store.put(context)


@pytest.mark.parametrize("forbidden", [
    "other_current_actions", "internal_global_state", "sustainability_threshold",
    "recommended_harvest", "full_dialogue",
])
def test_context_store_rejects_forbidden_fields(tmp_path, forbidden):
    value = make_context().to_dict()
    value[forbidden] = "SECRET"
    with pytest.raises(EvidenceIntegrityError):
        ContextStore(tmp_path).put(value)


def test_context_store_missing_and_mismatched_hash_fail_closed(tmp_path):
    store = ContextStore(tmp_path)
    with pytest.raises(EvidenceIntegrityError):
        store.get("0" * 64)
    context = make_context()
    digest = store.put(context)
    path = tmp_path / f"{digest}.json"
    value = json.loads(path.read_text())
    value["candidate_harvest"] += 1
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(EvidenceIntegrityError):
        store.get(digest)
