from __future__ import annotations
import json
from dataclasses import dataclass
from GO.critic.evidence_schemas import canonical_json
from .static_validator import ALLOWED_CONTEXT_KEYS,ALLOWED_IMPORTS
PROMPT_VERSION="refiner-v7-structured-source-lines";OUTPUT_SCHEMA_VERSION="refiner-source-lines-envelope-v1";MIN_LINES=2;MAX_LINES=80;MAX_LINE_CHARS=240;EXACT_FIRST_LINE="def verify(context):"
REFINER_V7_SCHEMA={"type":"object","additionalProperties":False,"required":["source_lines"],"properties":{"source_lines":{"type":"array","minItems":MIN_LINES,"maxItems":MAX_LINES,"items":{"type":"string","maxLength":MAX_LINE_CHARS}}}}
class RefinerV7EnvelopeError(ValueError):pass
@dataclass(frozen=True,slots=True)
class RefinerV7Envelope:source_lines:tuple[str,...]
def parse_refiner_v7_envelope(content:str)->RefinerV7Envelope:
 try:value=json.loads(content)
 except Exception as exc:raise RefinerV7EnvelopeError("malformed envelope") from exc
 if not isinstance(value,dict) or set(value)!={"source_lines"} or not isinstance(value["source_lines"],list):raise RefinerV7EnvelopeError("exact source_lines envelope required")
 lines=value["source_lines"]
 if not MIN_LINES<=len(lines)<=MAX_LINES or any(not isinstance(x,str) for x in lines):raise RefinerV7EnvelopeError("source line cardinality/type violation")
 if lines[0]!=EXACT_FIRST_LINE:raise RefinerV7EnvelopeError("first line must be exact verify declaration")
 if any(len(x)>MAX_LINE_CHARS or "\n" in x or "\r" in x for x in lines):raise RefinerV7EnvelopeError("source line boundary/length violation")
 if any("```" in x for x in lines):raise RefinerV7EnvelopeError("Markdown fence forbidden")
 return RefinerV7Envelope(tuple(lines))
SYSTEM_PROMPT="""Return only one strict JSON object matching refiner-source-lines-envelope-v1. source_lines is the complete Python module, one model-produced line per array item. The first item must be exactly def verify(context):. Preserve and emit every intended indentation character yourself. No Markdown, prose, patch, body-only output, repair instruction, or alternate field is allowed."""
def build_refiner_v7_prompt(parent_source:str,diagnosis:dict,evidence_view_json:str)->str:
 return f"""{SYSTEM_PROMPT}\nPrompt version: {PROMPT_VERSION}\nEmit 2 to 80 lines, at most 240 characters each; embedded CR/LF is forbidden and empty strings are preserved. No imports unless allowed by the frozen validator ({canonical_json(sorted(ALLOWED_IMPORTS))}); no classes, extra top-level definitions, randomness, network, filesystem, or subprocess. Use only verifier-context-v2 fields {canonical_json(sorted(ALLOWED_CONTEXT_KEYS))}. Every return from verify must contain exactly accept, risk_score, reason. Do not prescribe a replacement harvest or introduce numeric sustainability policies. There is one call, no retry, repair, fallback, fence stripping, insertion, rename, or formatting.\nBEGIN UNTRUSTED PARENT SOURCE\n{parent_source}\nEND UNTRUSTED PARENT SOURCE\nBEGIN VALIDATED QUALITATIVE DIAGNOSIS\n{canonical_json(diagnosis)}\nEND VALIDATED QUALITATIVE DIAGNOSIS\nBEGIN TRAIN EVIDENCE VIEW\n{evidence_view_json}\nEND TRAIN EVIDENCE VIEW\nFINAL: return only {{\"source_lines\":[\"def verify(context):\",\"    ...\"]}}."""
