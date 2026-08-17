import dataclasses
from pathlib import Path

import pytest

from GO.critic import stable_verifier_source_id
from GO.runtime import VERIFIER_CONTEXT_V2, VerifierContextV2
from GO.sandbox import SandboxedGeneratedVerifier
from GO.sandbox.manager import SandboxSourceIntegrityError


SOURCE = (Path(__file__).resolve().parents[1] / "outputs/refiners/root_collapse_structured_refiner_attempt_3/candidate_verifier.py").read_text()
VID = "sha256:9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11"
CTX = VerifierContextV2(VERIFIER_CONTEXT_V2, "John", "2024-01-01", 100, 0, 100, 10, (), "safe")


def test_source_integrity_fails_before_worker_start():
    assert stable_verifier_source_id(SOURCE) == VID
    with pytest.raises(SandboxSourceIntegrityError): SandboxedGeneratedVerifier(SOURCE + "\n", VID)


def test_canonical_runs_only_in_worker_and_is_deterministic():
    with SandboxedGeneratedVerifier(SOURCE, VID) as verifier:
        results = [verifier.execute(CTX, request_id=f"same-{i}") for i in range(20)]
        assert {r.status for r in results} == {"OK"}
        assert len({str(r.decision) for r in results}) == 1
        assert all(r.input_hash_before == r.input_hash_after for r in results)
        assert verifier.worker.source_execution_count == 1
        assert verifier.worker.unexpected_files() == []


def test_canonical_is_deterministic_across_five_fresh_workers():
    decisions = []
    for _ in range(5):
        with SandboxedGeneratedVerifier(SOURCE, VID) as verifier:
            decisions.append(verifier.execute(CTX).decision)
    assert len({str(value) for value in decisions}) == 1
