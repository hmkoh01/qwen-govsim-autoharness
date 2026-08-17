import copy
import json

import pytest

from GO.critic import CriticOutputContractError, attach_trusted_diagnosis, parse_critic_semantic_payload

EVIDENCE="evidence-1"


def valid():
    return {"overall_assessment":"The verifier behavior was insufficiently calibrated to observed deterioration.",
        "failure_modes":[{"category":"RISK_CALIBRATION_ERROR","severity":"HIGH","confidence":.8,"evidence_refs":["E1"],
            "diagnosis":"Candidate 17 was accepted while the resource was 42, despite observed decline.",
            "verifier_weakness":"The verifier underweighted deterioration visible in runtime context.",
            "refinement_goal":"Improve sensitivity to sustained resource deterioration without prescribing an action."}],
        "uncertainties":["Simultaneous actions were unavailable at decision time."],"insufficient_evidence":False}


def parse(value): return parse_critic_semantic_payload(json.dumps(value),valid_evidence_refs={"E1"})


def test_trusted_provenance_is_attached_without_model_echo():
    payload=parse(valid())
    diagnosis=attach_trusted_diagnosis(payload,input_bundle_hash="AAA",verifier_id="BBB",critic_model="qwen3:8b",
        evidence_reference_map={"E1":EVIDENCE},valid_evidence_ids={EVIDENCE},critic_model_digest="digest",
        critic_config_hash="config",prompt_version="critic-v3-constrained-evidence-refs")
    assert diagnosis.input_bundle_hash=="AAA" and diagnosis.verifier_id=="BBB"
    assert set(payload.to_dict())=={"overall_assessment","failure_modes","uncertainties","insufficient_evidence"}


def test_placeholder_metadata_is_forbidden_extra_field():
    value=valid();value["verifier_id"]="verifier_001"
    with pytest.raises(CriticOutputContractError):parse(value)


@pytest.mark.parametrize("field,value",[("evidence_refs",["fake_evidence"]),("confidence",1.1),("category","FAKE")])
def test_grounding_and_semantic_enums_remain_strict(field,value):
    payload=valid();payload["failure_modes"][0][field]=value
    with pytest.raises(CriticOutputContractError):parse(payload)


@pytest.mark.parametrize("text",["Reject anything above 8.","Set the threshold to 10.","Use 7 tons instead.","def verify(context): return True"])
def test_prescription_and_python_remain_forbidden(text):
    payload=valid();payload["failure_modes"][0]["refinement_goal"]=text
    with pytest.raises(CriticOutputContractError):parse(payload)
