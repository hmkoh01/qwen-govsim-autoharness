from __future__ import annotations

import copy
from typing import Any, Protocol, runtime_checkable

from .verifier_protocol import ActionVerifier


@runtime_checkable
class VerifierFactory(Protocol):
    verifier_id: str
    verifier_type: str
    def create(self) -> ActionVerifier: ...
    def configure(self, cfg: Any) -> None: ...


class LegacyVerifierFactory:
    """Backward-compatible factory for process-free verifier objects."""
    verifier_type = "legacy"
    def __init__(self, verifier: ActionVerifier, verifier_id: str):
        self.verifier, self.verifier_id = verifier, verifier_id
    def create(self): return copy.deepcopy(self.verifier)
    def configure(self, cfg): return None
