from __future__ import annotations

from typing import Protocol, runtime_checkable

from .verifier_types import VerifierContext, VerifierContextV2, VerifierDecision


@runtime_checkable
class ActionVerifier(Protocol):
    def verify(self, context: VerifierContext | VerifierContextV2) -> VerifierDecision:
        """Judge a candidate without environment, persona, runner, or logger access."""
        ...
