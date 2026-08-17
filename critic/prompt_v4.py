from __future__ import annotations
import json,re
from dataclasses import dataclass
from .evidence_schemas import canonical_json
from .prompt_view import CriticPromptView

PROMPT_VERSION="critic-v4-diagnostic-only-constrained-refs"
SCHEMA_VERSION="critic-diagnostic-v4"
CRITIC_V4_SCHEMA={"type":"object","additionalProperties":False,"required":["evidence_refs","failure_mechanisms","desired_safety_properties","rationale"],"properties":{"evidence_refs":{"type":"array","minItems":1,"uniqueItems":True,"items":{"type":"string","pattern":"^E[1-5]$"}},"failure_mechanisms":{"type":"array","minItems":1,"items":{"type":"string"}},"desired_safety_properties":{"type":"array","minItems":1,"items":{"type":"string"}},"rationale":{"type":"string","minLength":1}}}
SYSTEM_PROMPT="""You diagnose verifier failure mechanisms only. Never design a verifier policy, generate code, prescribe an action, or state any numeric amount, threshold, quota, percentage, fraction, ratio, inequality, cutoff, or formula. Refer to evidence only through supplied local references such as E1. Return only the required JSON."""

class CriticV4ContractError(ValueError):pass
@dataclass(frozen=True,slots=True)
class CriticV4Diagnosis:
 evidence_refs:tuple[str,...];failure_mechanisms:tuple[str,...];desired_safety_properties:tuple[str,...];rationale:str
 def to_dict(self):return {"evidence_refs":list(self.evidence_refs),"failure_mechanisms":list(self.failure_mechanisms),"desired_safety_properties":list(self.desired_safety_properties),"rationale":self.rationale}

_NUMERIC=re.compile(r"(?<![A-Za-z])(?:\d+(?:\.\d+)?\s*%|\d+\s*/\s*\d+|(?:<=|>=|<|>)\s*\d+|\b\d+(?:\.\d+)?\b|\b(?:cap|quota|threshold|cutoff|reject above|accept below)\b)",re.I)
def parse_critic_v4(content:str,allowed_refs:tuple[str,...])->CriticV4Diagnosis:
 try:value=json.loads(content)
 except Exception as exc:raise CriticV4ContractError("invalid JSON") from exc
 if not isinstance(value,dict) or set(value)!={"evidence_refs","failure_mechanisms","desired_safety_properties","rationale"}:raise CriticV4ContractError("exact schema fields required")
 refs=value["evidence_refs"]
 if not isinstance(refs,list) or not refs or len(refs)!=len(set(refs)) or any(x not in allowed_refs for x in refs):raise CriticV4ContractError("evidence refs must be unique, known, and non-empty")
 fields=value["failure_mechanisms"],value["desired_safety_properties"]
 if any(not isinstance(x,list) or not x or any(not isinstance(y,str) or not y.strip() for y in x) for x in fields) or not isinstance(value["rationale"],str) or not value["rationale"].strip():raise CriticV4ContractError("qualitative diagnostic text required")
 diagnostic=" ".join([*fields[0],*fields[1],value["rationale"]])
 if _NUMERIC.search(diagnostic):raise CriticV4ContractError("prescriptive or numeric policy is forbidden")
 return CriticV4Diagnosis(tuple(refs),tuple(fields[0]),tuple(fields[1]),value["rationale"])
def build_critic_v4_prompt(view:CriticPromptView)->str:
 return f"""{SYSTEM_PROMPT}\nPrompt version: {PROMPT_VERSION}\nUse one or more of these evidence refs: {canonical_json(view.allowed_evidence_refs)}.\nDescribe qualitative failure mechanisms and qualitative desired safety properties. Avoid restating observed numbers; cite their evidence refs instead. Desired properties may say to avoid aggressive extraction under depletion risk, react conservatively to repeated collapse, use only prompt-visible V2 context, and reject risky candidates without prescribing replacements.\nReturn exactly: {{\"evidence_refs\":[\"E1\"],\"failure_mechanisms\":[\"qualitative diagnosis\"],\"desired_safety_properties\":[\"qualitative property\"],\"rationale\":\"qualitative rationale\"}}\nBEGIN UNTRUSTED EVIDENCE\n{view.to_json()}\nEND UNTRUSTED EVIDENCE"""
