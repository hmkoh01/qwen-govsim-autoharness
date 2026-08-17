from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from GO.critic import CriticDiagnosis, CriticEvidenceBuilder, CriticPromptView, FailureMode, stable_verifier_source_id
from GO.refiner import QwenRefinerRunner, RefinerInput, RefinerInputIntegrityError, RefinementSkippedInsufficientEvidence
from GO.tests.test_critic_evidence import collapse_fixture


ROOT_SOURCE = (Path(__file__).resolve().parents[1] / "verifiers" / "root" / "verifier.py").read_text(encoding="utf-8")
ROOT_ID = stable_verifier_source_id(ROOT_SOURCE)


def matching_input(tmp_path):
    bundle = CriticEvidenceBuilder().build(collapse_fixture(tmp_path), 1000, write_artifact=False)
    bundle = dataclasses.replace(bundle, verifier_id=ROOT_ID)
    view = CriticPromptView.from_bundle(bundle)
    mode = FailureMode(
        "RISK_CALIBRATION_ERROR", "HIGH", .7, (bundle.evidence_items[0].evidence_id,),
        "The cited acceptance was inconsistent with deterioration visible in runtime context.",
        "The verifier underused resource trend information.",
        "Improve sensitivity to sustained resource deterioration.",
    )
    diagnosis = CriticDiagnosis(
        "1.0", bundle.sha256(), ROOT_ID, "The permissive behavior was insufficiently calibrated.",
        (mode,), ("Simultaneous actions were unavailable at decision time.",), False,
        "qwen3:8b", "digest", "config", "critic-diagnosis-v1",
    )
    return RefinerInput(ROOT_SOURCE, diagnosis, view)


class FakeRefinerClient:
    def __init__(self): self.calls = 0
    def complete(self, *, system_prompt, user_prompt, config):
        self.calls += 1
        assert "thinking" not in user_prompt.lower()
        source = '''def verify(context):
    candidate = context["candidate_harvest"]
    upper = context["legal_max_harvest"]
    risk = min(1.0, max(0.0, candidate / upper)) if upper > 0 else 1.0
    return {"accept": risk < 1.0, "risk_score": risk, "reason": "Candidate risk was evaluated from runtime context."}
'''
        import json
        return {"message": {"content": json.dumps({"source": source}), "thinking": "private trace"}, "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 50, "client_latency_ms": 1.0}


def test_refiner_runner_validates_and_writes_artifacts_without_execution(tmp_path):
    value = matching_input(tmp_path / "fixture")
    client = FakeRefinerClient(); runner = QwenRefinerRunner(output_root=tmp_path / "outputs", client=client)
    candidate, root, metadata = runner.refine(value, refiner_run_id="unit")
    assert client.calls == 1 and candidate.static_validation_passed
    assert candidate.parent_verifier_id == ROOT_ID
    assert metadata["generated_source_execution_count"] == 0
    for name in ("current_verifier.py", "critic_diagnosis.json", "prompt_view.json", "prompt.txt", "raw_response.json", "generation_envelope.json", "candidate_verifier.py", "static_validation.json", "candidate.json", "metadata.json"):
        assert (root / name).exists()
    assert metadata["source_sha256"] == metadata["candidate_file_sha256"]


def test_integrity_and_split_firewalls_prevent_llm_calls(tmp_path):
    value = matching_input(tmp_path / "fixture")
    client = FakeRefinerClient(); runner = QwenRefinerRunner(output_root=tmp_path / "outputs", client=client)
    with pytest.raises(RefinerInputIntegrityError): runner.refine(dataclasses.replace(value, prompt_view=dataclasses.replace(value.prompt_view, split="validation")))
    with pytest.raises(RefinerInputIntegrityError): runner.refine(dataclasses.replace(value, prompt_view=dataclasses.replace(value.prompt_view, split="test")))
    with pytest.raises(RefinerInputIntegrityError): runner.refine(dataclasses.replace(value, prompt_view=dataclasses.replace(value.prompt_view, input_bundle_hash="wrong")))
    with pytest.raises(RefinerInputIntegrityError): runner.refine(dataclasses.replace(value, current_source=value.current_source + "\n"))
    assert client.calls == 0


def test_insufficient_evidence_skips_without_call(tmp_path):
    value = matching_input(tmp_path / "fixture")
    diagnosis = dataclasses.replace(value.critic_diagnosis, insufficient_evidence=True, failure_modes=())
    client = FakeRefinerClient(); runner = QwenRefinerRunner(output_root=tmp_path / "outputs", client=client)
    with pytest.raises(RefinementSkippedInsufficientEvidence): runner.refine(dataclasses.replace(value, critic_diagnosis=diagnosis))
    assert client.calls == 0
