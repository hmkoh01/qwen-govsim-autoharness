from __future__ import annotations

import hashlib


def stable_verifier_source_id(source: str) -> str:
    if not isinstance(source, str):
        raise TypeError("verifier source must be UTF-8 text")
    canonical = source.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return f"sha256:{hashlib.sha256(canonical).hexdigest()}"
