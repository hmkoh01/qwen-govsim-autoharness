from __future__ import annotations

from .verifier_types import VerifierContext, VerifierContextV2, VerifierDecision


class NoOpVerifier:
    """Integration-only verifier that never changes or rejects a candidate."""

    def __init__(self) -> None:
        self.invocation_count = 0

    def verify(self, context: VerifierContext | VerifierContextV2) -> VerifierDecision:
        del context
        self.invocation_count += 1
        return VerifierDecision(
            accept=True,
            risk_score=0.0,
            reason="NoOp verifier accepted the candidate without intervention.",
        )
