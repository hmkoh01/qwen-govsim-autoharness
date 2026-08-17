from GO.runtime import ActionVerifier, NoOpVerifier
from GO.tests.test_verifier_context import make_context


def test_noop_satisfies_protocol_and_never_changes_candidate():
    verifier = NoOpVerifier()
    context = make_context()
    candidate_before = context.candidate_harvest
    assert isinstance(verifier, ActionVerifier)
    decision = verifier.verify(context)
    assert decision.accept is True
    assert decision.risk_score == 0.0
    assert decision.reason
    assert context.candidate_harvest == candidate_before
    assert verifier.invocation_count == 1
