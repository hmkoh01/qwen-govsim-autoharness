from __future__ import annotations

import json
from dataclasses import dataclass


REFINER_GENERATION_SCHEMA = {
    "type": "object",
    "properties": {"source": {"type": "string"}},
    "required": ["source"],
    "additionalProperties": False,
}


class RefinerEnvelopeError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class RefinerGenerationEnvelope:
    source: str

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source}


def parse_refiner_generation_envelope(content: str) -> RefinerGenerationEnvelope:
    try:
        value = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise RefinerEnvelopeError("INVALID_JSON", f"invalid Refiner envelope JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise RefinerEnvelopeError("INVALID_ENVELOPE", "Refiner envelope must be a JSON object")
    if set(value) != {"source"}:
        raise RefinerEnvelopeError("INVALID_ENVELOPE_FIELDS", "Refiner envelope must contain exactly source")
    if not isinstance(value["source"], str):
        raise RefinerEnvelopeError("SOURCE_NOT_STRING", "source must be a string")
    source = value["source"].replace("\r\n", "\n").replace("\r", "\n")
    if not source:
        raise RefinerEnvelopeError("EMPTY_SOURCE", "source must be non-empty")
    if "```" in source:
        raise RefinerEnvelopeError("MARKDOWN_FENCE_IN_SOURCE", "source must not contain Markdown fences")
    return RefinerGenerationEnvelope(source)
