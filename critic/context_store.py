from __future__ import annotations

import json
from pathlib import Path

from GO.runtime import VERIFIER_CONTEXT_V2, VerifierContext, VerifierContextV2


class EvidenceIntegrityError(RuntimeError):
    pass


class ContextHashCollisionError(EvidenceIntegrityError):
    pass


_ALLOWED_FIELDS = frozenset(VerifierContext.__dataclass_fields__)
_V2_FIELDS = frozenset(VerifierContextV2.__dataclass_fields__)


class ContextStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    @staticmethod
    def _validate_dict(value: dict) -> VerifierContext | VerifierContextV2:
        fields = _V2_FIELDS if isinstance(value,dict) and value.get("schema_version")==VERIFIER_CONTEXT_V2 else _ALLOWED_FIELDS
        cls = VerifierContextV2 if fields is _V2_FIELDS else VerifierContext
        if not isinstance(value, dict) or set(value) != fields:
            extras = set(value) - fields if isinstance(value, dict) else set()
            missing = fields - set(value) if isinstance(value, dict) else fields
            raise EvidenceIntegrityError(f"malformed/forbidden context fields; extras={sorted(extras)}, missing={sorted(missing)}")
        try:
            normalized = dict(value)
            normalized["retrieved_memories"] = tuple(normalized["retrieved_memories"])
            return cls(**normalized)
        except Exception as exc:
            raise EvidenceIntegrityError(f"malformed VerifierContext: {type(exc).__name__}: {exc}") from exc

    def put(self, context: VerifierContext | VerifierContextV2 | dict) -> str:
        value = context if isinstance(context,(VerifierContext,VerifierContextV2)) else self._validate_dict(context)
        digest = value.sha256()
        canonical = value.to_json()
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{digest}.json"
        if path.exists():
            if path.read_text(encoding="utf-8") != canonical:
                raise ContextHashCollisionError(f"context hash collision/integrity failure: {digest}")
            return digest
        path.write_text(canonical, encoding="utf-8")
        return digest

    def get(self, full_context_hash: str, *, required_schema_version: str | None = None) -> VerifierContext | VerifierContextV2:
        if not isinstance(full_context_hash, str) or len(full_context_hash) != 64:
            raise EvidenceIntegrityError("invalid full_context_hash")
        path = self.directory / f"{full_context_hash}.json"
        if not path.exists():
            raise EvidenceIntegrityError(f"context file missing: {full_context_hash}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise EvidenceIntegrityError(f"malformed context JSON: {full_context_hash}") from exc
        context = self._validate_dict(raw)
        actual=getattr(context,"schema_version","verifier-context-v1")
        if required_schema_version is not None and actual!=required_schema_version:
            raise EvidenceIntegrityError(f"context schema firewall: required {required_schema_version}, got {actual}")
        if context.sha256() != full_context_hash:
            raise EvidenceIntegrityError(f"context hash mismatch: {full_context_hash}")
        return context
