from __future__ import annotations
import json
from dataclasses import dataclass
from GO.critic.evidence_schemas import canonical_json
from .static_validator import ALLOWED_CONTEXT_KEYS,ALLOWED_IMPORTS

PROMPT_VERSION="refiner-v6-exact-verify-source"
OUTPUT_SCHEMA_VERSION="refiner-source-envelope-v2"
REFINER_V6_SCHEMA={"type":"object","additionalProperties":False,"required":["source"],"properties":{"source":{"type":"string","minLength":1}}}
SYSTEM_PROMPT="""Return exactly one strict JSON object whose only field is source. The source value must be a complete Python module and nothing else. No Markdown, prose, fallback, repair, or alternate implementation is allowed."""
class RefinerV6EnvelopeError(ValueError):pass
@dataclass(frozen=True,slots=True)
class RefinerV6Envelope:source:str
def parse_refiner_v6_envelope(content:str)->RefinerV6Envelope:
 try:value=json.loads(content)
 except Exception as exc:raise RefinerV6EnvelopeError("malformed envelope") from exc
 if not isinstance(value,dict) or set(value)!={"source"} or not isinstance(value["source"],str) or not value["source"]:raise RefinerV6EnvelopeError("exact non-empty string source required")
 if "```" in value["source"]:raise RefinerV6EnvelopeError("Markdown source forbidden")
 return RefinerV6Envelope(value["source"])
def build_refiner_v6_prompt(parent_source:str,diagnosis:dict,evidence_view_json:str)->str:
 return f"""{SYSTEM_PROMPT}\nPrompt version: {PROMPT_VERSION}\nYOUR SOURCE MUST DEFINE EXACTLY:\ndef verify(context):\n\nInvalid names include verify_candidate, verify_harvest, verify_action, check, and validate.\nEvery return from verify must be a literal dictionary with exactly the keys accept, risk_score, and reason.\nMandatory structural skeleton (API structure only, not a sustainability policy):\ndef verify(context):\n    ...\n    return {{\"accept\": ..., \"risk_score\": ..., \"reason\": \"...\"}}\nAllowed V2 context keys: {canonical_json(sorted(ALLOWED_CONTEXT_KEYS))}\nAllowed imports: {canonical_json(sorted(ALLOWED_IMPORTS))}\nThe source string must contain Python source only: no explanation, Markdown fence, Here is text, bullets, analysis, or prose outside valid Python syntax. Do not call verify. Do not return replacement actions.\nBefore returning the single JSON envelope, internally check: exact def verify(context), Python syntax, exact return keys, allowed V2 context keys, allowed imports, and no Markdown/prose.\nThere is one call only. No retry, repair, fallback, function rename, syntax correction, source substitution, or second generation occurs. Raw source is passed unchanged to static validation.\nBEGIN UNTRUSTED PARENT SOURCE\n{parent_source}\nEND UNTRUSTED PARENT SOURCE\nBEGIN VALIDATED QUALITATIVE DIAGNOSIS\n{canonical_json(diagnosis)}\nEND VALIDATED QUALITATIVE DIAGNOSIS\nBEGIN TRAIN EVIDENCE VIEW\n{evidence_view_json}\nEND TRAIN EVIDENCE VIEW\nFINAL: return only {{\"source\": \"<complete Python module>\"}}."""
