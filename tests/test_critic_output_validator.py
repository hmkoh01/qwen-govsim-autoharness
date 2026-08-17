from __future__ import annotations

import copy
import json

import pytest

from GO.critic import CriticOutputContractError, parse_critic_output


EVIDENCE_ID = "evidence-1"


def valid_output():
    return {
        "schema_version": "1.0", "input_bundle_hash": "bundle-hash", "verifier_id": "noop",
        "overall_assessment": "The accepted decisions were poorly calibrated to the observed deterioration.",
        "failure_modes": [{
            "category": "RISK_CALIBRATION_ERROR", "severity": "HIGH", "confidence": .8,
            "evidence_ids": [EVIDENCE_ID],
            "diagnosis": "Candidate 17 was accepted while the resource was 42, despite evidence of decline.",
            "verifier_weakness": "The verifier underweighted deterioration visible in runtime context.",
            "refinement_goal": "Make acceptance more conservative when available context shows sustained deterioration.",
        }],
        "uncertainties": ["Other agents' simultaneous actions were unavailable at decision time."],
        "insufficient_evidence": False,
    }


def parse(value):
    return parse_critic_output(
        json.dumps(value), input_bundle_hash="bundle-hash", verifier_id="noop",
        valid_evidence_ids={EVIDENCE_ID}, critic_model="qwen3:8b", critic_model_digest="digest",
        critic_config_hash="config", prompt_version="critic-diagnosis-v1",
    )


def test_valid_json_and_outer_markdown_fence_pass():
    value = valid_output()
    assert parse(value).failure_modes[0].confidence == .8
    fenced = "```json\n" + json.dumps(value) + "\n```"
    assert parse_critic_output(
        fenced, input_bundle_hash="bundle-hash", verifier_id="noop",
        valid_evidence_ids={EVIDENCE_ID}, critic_model="qwen3:8b", critic_model_digest="digest",
        critic_config_hash="config", prompt_version="critic-diagnosis-v1",
    )


@pytest.mark.parametrize("mutation", [
    lambda x: x["failure_modes"][0].update(evidence_ids=["invented"]),
    lambda x: x.update(input_bundle_hash="wrong"),
    lambda x: x["failure_modes"][0].update(confidence=1.1),
    lambda x: x["failure_modes"][0].update(category="NOT_A_CATEGORY"),
    lambda x: x["failure_modes"][0].update(diagnosis="def verify(context): return True"),
    lambda x: x["failure_modes"][0].update(refinement_goal="Reject anything above 8."),
    lambda x: x["failure_modes"][0].update(refinement_goal="If resource < 50: return False"),
    lambda x: x["failure_modes"][0].update(diagnosis="The verifier should have known that the other agents would harvest heavily."),
])
def test_contract_violations_fail(mutation):
    value = valid_output(); mutation(value)
    with pytest.raises(CriticOutputContractError): parse(value)


def test_observed_numbers_are_allowed_but_numeric_policy_is_not():
    value = valid_output()
    value["failure_modes"][0]["diagnosis"] = "Candidate 17 was accepted while the current resource was 42."
    assert parse(value)
    value["failure_modes"][0]["refinement_goal"] = "The agent should harvest 8."
    with pytest.raises(CriticOutputContractError): parse(value)


def test_thinking_is_never_parser_input():
    with pytest.raises(CriticOutputContractError):
        parse_critic_output(
            "", input_bundle_hash="bundle-hash", verifier_id="noop", valid_evidence_ids={EVIDENCE_ID},
            critic_model="qwen3:8b", critic_model_digest="digest", critic_config_hash="config",
            prompt_version="critic-diagnosis-v1",
        )
