from __future__ import annotations

import dataclasses
import json
import re

import pytest

from GO.critic import (
    CriticEvidenceBuilder, CriticIneligibleBundleError, CriticInputSplitError,
    QwenCriticRunner,
)
from GO.tests.test_critic_evidence import collapse_fixture, write_fixture
from GO.critic.critic_runner import CRITIC_RESPONSE_FORMAT, build_critic_response_format


class FakeCriticClient:
    def __init__(self): self.calls = 0
    def complete(self, *, system_prompt, user_prompt, config, response_format):
        self.calls += 1
        assert response_format["properties"]["failure_modes"]["items"]["properties"]["evidence_refs"]["items"]["enum"] == ["E1", "E2", "E3", "E4", "E5"]
        content = {
            "overall_assessment": "The verifier behavior was insufficiently calibrated to the observed context.",
            "failure_modes": [{
                "category": "RISK_CALIBRATION_ERROR", "severity": "HIGH", "confidence": .7,
                "evidence_refs": ["E1"], "diagnosis": "The cited accepted decision was inconsistent with visible deterioration.",
                "verifier_weakness": "The verifier underused resource trend information available at decision time.",
                "refinement_goal": "Improve sensitivity to sustained resource deterioration without prescribing an action.",
            }],
            "uncertainties": ["Simultaneous actions were not available at decision time."],
            "insufficient_evidence": False,
        }
        return {"message": {"content": json.dumps(content), "thinking": "private trace"}, "done_reason": "stop", "prompt_eval_count": 100, "eval_count": 50, "client_latency_ms": 1.2}


def test_runner_writes_reproducible_artifacts(tmp_path):
    bundle = CriticEvidenceBuilder().build(collapse_fixture(tmp_path / "fixture"), 1000, write_artifact=False)
    client = FakeCriticClient()
    runner = QwenCriticRunner(output_root=tmp_path / "critics", client=client)
    diagnosis, root, metadata = runner.diagnose(bundle, critic_run_id="unit")
    assert client.calls == 1 and metadata["status"] == "success"
    assert diagnosis.input_bundle_hash == bundle.sha256()
    assert diagnosis.stable_id().startswith("sha256:")
    for name in ("input_bundle.json", "prompt_view.json", "evidence_reference_map.json", "prompt.txt", "raw_response.json", "semantic_payload.json", "diagnosis.json", "metadata.json"):
        assert (root / name).exists()
    assert json.loads((root / "raw_response.json").read_text())["message"]["thinking"] == "private trace"
    semantic = json.loads((root / "semantic_payload.json").read_text())
    assert "verifier_id" not in semantic and "input_bundle_hash" not in semantic
    assert semantic["failure_modes"][0]["evidence_refs"] == ["E1"]
    assert diagnosis.failure_modes[0].evidence_ids == (bundle.evidence_items[0].evidence_id,)
    assert metadata["provenance_source"]["verifier_id"] == "trusted_runner"


def test_runner_validation_test_and_ineligible_firewalls_call_model_zero_times(tmp_path):
    bundle = CriticEvidenceBuilder().build(collapse_fixture(tmp_path / "fixture"), 1000, write_artifact=False)
    client = FakeCriticClient(); runner = QwenCriticRunner(output_root=tmp_path / "critics", client=client)
    with pytest.raises(CriticInputSplitError): runner.diagnose(dataclasses.replace(bundle, split="validation"))
    with pytest.raises(CriticInputSplitError): runner.diagnose(dataclasses.replace(bundle, split="test"))
    with pytest.raises(CriticIneligibleBundleError): runner.diagnose(dataclasses.replace(bundle, eligible_for_critic=False))
    assert client.calls == 0


def test_confidence_schema_has_bounds_but_no_default_or_zero_example():
    confidence = CRITIC_RESPONSE_FORMAT["properties"]["failure_modes"]["items"]["properties"]["confidence"]
    assert confidence == {"type": "number", "minimum": 0.0, "maximum": 1.0}
    assert "default" not in confidence and "example" not in confidence
    assert set(CRITIC_RESPONSE_FORMAT["properties"]) == {"overall_assessment", "failure_modes", "uncertainties", "insufficient_evidence"}
    refs = build_critic_response_format(("E1",))["properties"]["failure_modes"]["items"]["properties"]["evidence_refs"]
    assert refs == {"type":"array", "uniqueItems":True, "items":{"type":"string", "enum":["E1"]}}
