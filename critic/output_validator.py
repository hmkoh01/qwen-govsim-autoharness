from __future__ import annotations

import json
import re
from typing import Any

from .diagnosis_schemas import CriticDiagnosis, CriticSemanticFailureMode, CriticSemanticPayload, FailureCategory, FailureMode, Severity


class CriticOutputContractError(ValueError):
    pass


_PRESCRIPTIVE = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\b(?:harvest|catch)\s+\d+(?:\.\d+)?\b",
    r"\breject(?:\s+anything)?\s+(?:above|over|greater than)\s+\d",
    r"\baccept(?:\s+anything)?\s+(?:below|under|less than)\s+\d",
    r"\bthreshold\s*(?:=|of|to)\s*\d",
    r"\bif\s+(?:the\s+)?resource\s*(?:<|<=|>|>=)\s*\d",
    r"\bset\s+(?:the\s+)?risk(?: score)?\s+to\s+\d",
    r"\b(?:should|must)\s+(?:harvest|catch)\s+\d",
    r"\buse\s+\d+(?:\.\d+)?\s+tons?\s+instead\b",
))
_CODE = tuple(re.compile(pattern, re.IGNORECASE | re.MULTILINE) for pattern in (
    r"\bdef\s+[A-Za-z_]\w*\s*\(", r"^\s*if\s+.+:\s*$",
    r"^\s*(?:return|elif|else:)\b", r"```(?:python)?",
))
_POSTHOC_MISUSE = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"the verifier should have known (?:that )?the other agents would",
    r"the verifier knew the final allocation",
    r"the verifier could see the simultaneous actions",
))


def validate_non_prescriptive_text(text: str) -> None:
    if not isinstance(text, str) or not text.strip():
        raise CriticOutputContractError("diagnostic text must be non-empty")
    if any(pattern.search(text) for pattern in _PRESCRIPTIVE):
        raise CriticOutputContractError("prescriptive numeric policy is forbidden")
    if any(pattern.search(text) for pattern in _CODE):
        raise CriticOutputContractError("Python/pseudocode is forbidden")
    if any(pattern.search(text) for pattern in _POSTHOC_MISUSE):
        raise CriticOutputContractError("obvious post-hoc information misuse is forbidden")


def strip_outer_json_fence(content: str) -> str:
    value = content.strip()
    match = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\n?```", value, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else value


def parse_critic_output(
    content: str, *, input_bundle_hash: str, verifier_id: str,
    valid_evidence_ids: set[str], critic_model: str, critic_model_digest: str,
    critic_config_hash: str, prompt_version: str,
) -> CriticDiagnosis:
    try:
        raw = json.loads(strip_outer_json_fence(content))
    except Exception as exc:
        raise CriticOutputContractError("critic final content is not valid JSON") from exc
    required = {
        "schema_version", "input_bundle_hash", "verifier_id", "overall_assessment",
        "failure_modes", "uncertainties", "insufficient_evidence",
    }
    if not isinstance(raw, dict) or set(raw) != required:
        raise CriticOutputContractError("critic output fields do not exactly match schema")
    if raw["input_bundle_hash"] != input_bundle_hash or raw["verifier_id"] != verifier_id:
        raise CriticOutputContractError("critic output references the wrong input")
    if raw["schema_version"] != "1.0":
        raise CriticOutputContractError("unsupported critic diagnosis schema version")
    if not isinstance(raw["failure_modes"], list) or not isinstance(raw["uncertainties"], list) or not isinstance(raw["insufficient_evidence"], bool):
        raise CriticOutputContractError("critic output contains invalid field types")
    validate_non_prescriptive_text(raw["overall_assessment"])
    uncertainties = tuple(str(value) for value in raw["uncertainties"])
    for value in uncertainties:
        validate_non_prescriptive_text(value)
    modes = []
    mode_fields = {"category", "severity", "confidence", "evidence_ids", "diagnosis", "verifier_weakness", "refinement_goal"}
    for value in raw["failure_modes"]:
        if not isinstance(value, dict) or set(value) != mode_fields:
            raise CriticOutputContractError("failure mode fields do not exactly match schema")
        try:
            category = FailureCategory(value["category"])
            severity = Severity(value["severity"])
            confidence = float(value["confidence"])
        except Exception as exc:
            raise CriticOutputContractError("unknown category/severity/confidence") from exc
        if isinstance(value["confidence"], bool) or not 0.0 <= confidence <= 1.0:
            raise CriticOutputContractError("confidence must be within [0,1]")
        ids = tuple(value["evidence_ids"] if isinstance(value["evidence_ids"], list) else ())
        if any(item not in valid_evidence_ids for item in ids):
            raise CriticOutputContractError("failure mode references unknown evidence ID")
        if category != FailureCategory.INSUFFICIENT_EVIDENCE and not ids:
            raise CriticOutputContractError("grounded failure mode requires evidence IDs")
        for field in ("diagnosis", "verifier_weakness", "refinement_goal"):
            validate_non_prescriptive_text(value[field])
        modes.append(FailureMode(category.value, severity.value, confidence, ids, value["diagnosis"], value["verifier_weakness"], value["refinement_goal"]))
    return CriticDiagnosis(
        str(raw["schema_version"]), input_bundle_hash, verifier_id,
        str(raw["overall_assessment"]), tuple(modes), uncertainties,
        raw["insufficient_evidence"], critic_model, critic_model_digest,
        critic_config_hash, prompt_version,
    )


class CriticEvidenceReferenceError(CriticOutputContractError):
    pass


def validate_evidence_reference_map(reference_map: dict[str, str], *, valid_evidence_ids: set[str]) -> None:
    expected_refs = {f"E{index}" for index in range(1, len(valid_evidence_ids) + 1)}
    if set(reference_map) != expected_refs or len(set(reference_map.values())) != len(reference_map):
        raise CriticEvidenceReferenceError("evidence reference mapping is not one-to-one and complete")
    if set(reference_map.values()) != valid_evidence_ids:
        raise CriticEvidenceReferenceError("evidence reference mapping does not match the bundle")


def parse_critic_semantic_payload(content: str, *, valid_evidence_refs: set[str]) -> CriticSemanticPayload:
    try:
        raw = json.loads(content)
    except Exception as exc:
        raise CriticOutputContractError("critic semantic payload is not strict JSON") from exc
    required = {"overall_assessment", "failure_modes", "uncertainties", "insufficient_evidence"}
    if not isinstance(raw, dict) or set(raw) != required:
        raise CriticOutputContractError("critic semantic payload fields do not exactly match schema")
    if not isinstance(raw["failure_modes"], list) or not isinstance(raw["uncertainties"], list) or not isinstance(raw["insufficient_evidence"], bool):
        raise CriticOutputContractError("critic semantic payload contains invalid field types")
    validate_non_prescriptive_text(raw["overall_assessment"])
    uncertainties = tuple(raw["uncertainties"])
    if any(not isinstance(value, str) for value in uncertainties):
        raise CriticOutputContractError("uncertainties must contain strings")
    for value in uncertainties: validate_non_prescriptive_text(value)
    fields = {"category", "severity", "confidence", "evidence_refs", "diagnosis", "verifier_weakness", "refinement_goal"}
    modes = []
    for value in raw["failure_modes"]:
        if not isinstance(value, dict) or set(value) != fields:
            raise CriticOutputContractError("failure mode fields do not exactly match schema")
        try:
            category, severity = FailureCategory(value["category"]), Severity(value["severity"])
            confidence = float(value["confidence"])
        except Exception as exc:
            raise CriticOutputContractError("unknown category/severity/confidence") from exc
        if isinstance(value["confidence"], bool) or not 0 <= confidence <= 1:
            raise CriticOutputContractError("confidence must be within [0,1]")
        refs = tuple(value["evidence_refs"] if isinstance(value["evidence_refs"], list) else ())
        if len(refs) != len(set(refs)):
            raise CriticEvidenceReferenceError("duplicate evidence reference")
        if any(not isinstance(item, str) or item not in valid_evidence_refs for item in refs):
            raise CriticEvidenceReferenceError("failure mode references unknown evidence reference")
        if category != FailureCategory.INSUFFICIENT_EVIDENCE and not refs:
            raise CriticEvidenceReferenceError("grounded failure mode requires evidence references")
        for field in ("diagnosis", "verifier_weakness", "refinement_goal"):
            validate_non_prescriptive_text(value[field])
        modes.append(CriticSemanticFailureMode(category.value, severity.value, confidence, refs, value["diagnosis"], value["verifier_weakness"], value["refinement_goal"]))
    return CriticSemanticPayload(str(raw["overall_assessment"]), tuple(modes), uncertainties, raw["insufficient_evidence"])


def attach_trusted_diagnosis(payload: CriticSemanticPayload, *, input_bundle_hash: str, verifier_id: str,
                             evidence_reference_map: dict[str, str], valid_evidence_ids: set[str],
                             critic_model: str, critic_model_digest: str, critic_config_hash: str,
                             prompt_version: str) -> CriticDiagnosis:
    validate_evidence_reference_map(evidence_reference_map, valid_evidence_ids=valid_evidence_ids)
    modes = tuple(FailureMode(mode.category, mode.severity, mode.confidence,
                              tuple(evidence_reference_map[ref] for ref in mode.evidence_refs),
                              mode.diagnosis, mode.verifier_weakness, mode.refinement_goal)
                  for mode in payload.failure_modes)
    if any(evidence_id not in valid_evidence_ids for mode in modes for evidence_id in mode.evidence_ids):
        raise CriticEvidenceReferenceError("resolved diagnosis is not grounded in the bundle")
    return CriticDiagnosis("1.0", input_bundle_hash, verifier_id, payload.overall_assessment, modes,
                           payload.uncertainties, payload.insufficient_evidence, critic_model, critic_model_digest,
                           critic_config_hash, prompt_version)
