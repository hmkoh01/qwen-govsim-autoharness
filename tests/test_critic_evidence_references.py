from __future__ import annotations

import dataclasses
import json

import pytest

from GO.critic import (
    CriticEvidenceBuilder, CriticEvidenceReferenceError, CriticPromptView,
    attach_trusted_diagnosis, parse_critic_semantic_payload,
)
from GO.critic.critic_runner import build_critic_response_format
from GO.tests.test_critic_evidence import collapse_fixture


def semantic(refs):
    return {"overall_assessment":"The verifier underweighted visible deterioration.",
        "failure_modes":[{"category":"RISK_CALIBRATION_ERROR","severity":"HIGH","confidence":.8,
            "evidence_refs":refs,"diagnosis":"The cited decisions were inconsistent with visible deterioration.",
            "verifier_weakness":"Resource trends were underused at decision time.",
            "refinement_goal":"Improve sensitivity to sustained deterioration without prescribing an action."}],
        "uncertainties":["Simultaneous actions were unavailable at decision time."],"insufficient_evidence":False}


def test_five_reference_schema_and_strict_parser(tmp_path):
    bundle=CriticEvidenceBuilder().build(collapse_fixture(tmp_path),1000,write_artifact=False)
    view=CriticPromptView.from_bundle(bundle); allowed=view.allowed_evidence_refs
    assert allowed == ("E1","E2","E3","E4","E5")
    schema=build_critic_response_format(allowed)
    assert schema["properties"]["failure_modes"]["items"]["properties"]["evidence_refs"]["items"]["enum"] == list(allowed)
    for refs in (["E1"],["E1","E5"]): parse_critic_semantic_payload(json.dumps(semantic(refs)),valid_evidence_refs=set(allowed))
    for refs in (["E6"],["E1E5"],["fake"],["E1","E1"]):
        with pytest.raises(CriticEvidenceReferenceError):
            parse_critic_semantic_payload(json.dumps(semantic(refs)),valid_evidence_refs=set(allowed))


def test_one_reference_schema_and_parser(tmp_path):
    bundle=CriticEvidenceBuilder().build(collapse_fixture(tmp_path),1000,write_artifact=False)
    one=dataclasses.replace(bundle,evidence_items=bundle.evidence_items[:1])
    view=CriticPromptView.from_bundle(one)
    assert view.allowed_evidence_refs == ("E1",)
    assert build_critic_response_format(view.allowed_evidence_refs)["properties"]["failure_modes"]["items"]["properties"]["evidence_refs"]["items"]["enum"] == ["E1"]
    parse_critic_semantic_payload(json.dumps(semantic(["E1"])),valid_evidence_refs={"E1"})
    with pytest.raises(CriticEvidenceReferenceError):
        parse_critic_semantic_payload(json.dumps(semantic(["E2"])),valid_evidence_refs={"E1"})


def test_trusted_resolution_preserves_model_order_and_rejects_tampering(tmp_path):
    bundle=CriticEvidenceBuilder().build(collapse_fixture(tmp_path),1000,write_artifact=False)
    view=CriticPromptView.from_bundle(bundle); valid={item.evidence_id for item in bundle.evidence_items}
    payload=parse_critic_semantic_payload(json.dumps(semantic(["E2","E4"])),valid_evidence_refs=set(view.allowed_evidence_refs))
    diagnosis=attach_trusted_diagnosis(payload,input_bundle_hash=bundle.sha256(),verifier_id=bundle.verifier_id,
        evidence_reference_map=view.reference_map_dict(),valid_evidence_ids=valid,critic_model="qwen3:8b",
        critic_model_digest="digest",critic_config_hash="config",prompt_version="critic-v3-constrained-evidence-refs")
    assert diagnosis.failure_modes[0].evidence_ids == (bundle.evidence_items[1].evidence_id,bundle.evidence_items[3].evidence_id)
    tampered=view.reference_map_dict();tampered["E1"]="missing"
    with pytest.raises(CriticEvidenceReferenceError):
        attach_trusted_diagnosis(payload,input_bundle_hash=bundle.sha256(),verifier_id=bundle.verifier_id,
            evidence_reference_map=tampered,valid_evidence_ids=valid,critic_model="qwen3:8b",
            critic_model_digest="digest",critic_config_hash="config",prompt_version="critic-v3-constrained-evidence-refs")
