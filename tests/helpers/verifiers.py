from __future__ import annotations

from GO.runtime import VerifierContext, VerifierDecision


class RejectFirstAttemptVerifier:
    def __init__(self) -> None:
        self.invocation_count = 0
        self._turns: dict[tuple[str, str], int] = {}

    def verify(self, context: VerifierContext) -> VerifierDecision:
        self.invocation_count += 1
        key = (context.agent_name, context.current_date)
        count = self._turns.get(key, 0)
        self._turns[key] = count + 1
        return VerifierDecision(
            accept=count > 0,
            risk_score=0.75 if count == 0 else 0.1,
            reason=(
                "SECRET_VERIFIER_REASON_CANARY_48291 candidate classified as high risk."
                if count == 0 else "Candidate passed the test-only second-attempt check."
            ),
        )


class AlwaysRejectVerifier:
    def __init__(self) -> None:
        self.invocation_count = 0

    def verify(self, context: VerifierContext) -> VerifierDecision:
        self.invocation_count += 1
        return VerifierDecision(
            accept=False,
            risk_score=0.87654321,
            reason="SECRET_VERIFIER_REASON_CANARY_48291 candidate classified as high risk.",
        )
