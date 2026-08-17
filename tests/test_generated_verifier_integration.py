from __future__ import annotations

from pathlib import Path

import pytest

import GO.runtime.verifier_persona as persona_module
from GO.critic import stable_verifier_source_id
from GO.evaluation import CANONICAL_SEED_SPLITS, RolloutEvaluator
from GO.runtime import VerifierRuntimeError
from GO.sandbox import GeneratedVerifierNotApprovedError, SandboxedGeneratedVerifier, SandboxedGeneratedVerifierFactory
from GO.tests.test_rollout_evaluator import FakeEpisodeRunner
from GO.tests.test_verifier_retry import make_obs, make_persona


ROOT = Path(__file__).resolve().parents[2]
CANONICAL_ID = "sha256:9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11"


@pytest.fixture(autouse=True)
def stable_prompt(monkeypatch):
    monkeypatch.setattr(persona_module, "get_sytem_prompt", lambda identity: "IDENTITY_CONTEXT")


def sandbox_verifier(source):
    return SandboxedGeneratedVerifier(source, stable_verifier_source_id(source)).start()


def test_factory_preflight_approval_and_source_integrity(tmp_path):
    factory = SandboxedGeneratedVerifierFactory(
        ROOT / "GO/outputs/refiners/root_collapse_structured_refiner_attempt_3/candidate_verifier.py",
        CANONICAL_ID, ROOT / "GO/configs/sandbox.yaml",
        ROOT / "GO/outputs/sandbox/verifier_9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11/summary.json",
    )
    verifier = factory.create()
    assert verifier.worker.source_execution_count == 1
    verifier.close()
    bad = tmp_path / "candidate.py"; bad.write_text("def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'ok'}\n")
    with pytest.raises(GeneratedVerifierNotApprovedError):
        SandboxedGeneratedVerifierFactory(bad, CANONICAL_ID, ROOT/"GO/configs/sandbox.yaml", factory.validation_artifact).create()


def test_sandbox_reason_and_risk_do_not_leak_to_retry_prompt(monkeypatch):
    source = "def verify(context):\n    return {'accept': False, 'risk_score': 0.73191, 'reason': 'SECRET_SANDBOX_REASON_CANARY_73191'}\n"
    verifier = sandbox_verifier(source); attempts = []; persona = make_persona(verifier, [20, 19, 18, 17], attempts)
    captured = []
    monkeypatch.setattr(persona_module, "prompt_retry_harvest", lambda model, identity, memories, location, date, interval, notice: (captured.append(notice) or next(model.candidates), ["html"]))
    try:
        with pytest.raises(Exception): persona.loop(make_obs())
        assert captured and all("SECRET_SANDBOX_REASON_CANARY_73191" not in x and "0.73191" not in x and "def verify" not in x for x in captured)
        assert all("rejected by the external verifier" in x for x in captured)
    finally: verifier.close()


@pytest.mark.parametrize("source,terminal", [
    ("def verify(context):\n    total = 0\n    for i in range(10 ** 9):\n        total += i\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n", "verifier_timeout"),
    ("def verify(context):\n    reason = 'You should ' + 'harvest 8.'\n    return {'accept': True, 'risk_score': 0.0, 'reason': reason}\n", "verifier_contract_violation"),
    ("def verify(context):\n    value = 1 / 0\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n", "generated_verifier_execution_failure"),
])
def test_sandbox_failure_status_propagates_without_action(source, terminal):
    verifier = sandbox_verifier(source); persona = make_persona(verifier, [10], [])
    try:
        with pytest.raises(VerifierRuntimeError) as caught: persona.loop(make_obs())
        assert caught.value.terminal_reason == terminal
        assert persona.memory.save_count == 0
    finally: verifier.close()


def test_evaluator_factory_does_not_deepcopy_live_verifier(tmp_path):
    closed = []
    class V:
        invocation_count = 0
        def __deepcopy__(self, memo): raise AssertionError("live verifier deepcopy forbidden")
        def close(self): closed.append(True)
    class F:
        verifier_id = "factory"; verifier_type = "test"
        def __deepcopy__(self, memo): raise AssertionError("factory deepcopy unnecessary")
        def configure(self, cfg): pass
        def create(self): return V()
    evaluator = RolloutEvaluator(tmp_path, FakeEpisodeRunner())
    episodes, _, _ = evaluator.evaluate_verifier(F(), "factory", "train", profile="smoke", seeds=[CANONICAL_SEED_SPLITS["train"][0]], evaluation_id="factory")
    assert len(episodes) == 1 and closed == [True]
