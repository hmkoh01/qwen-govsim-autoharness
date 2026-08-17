from __future__ import annotations

import pytest
from pathlib import Path

from GO.refiner import validate_generated_verifier


VALID = '''def verify(context):
    candidate = context["candidate_harvest"]
    upper = context["legal_max_harvest"]
    risk = 0.0
    if upper > 0:
        risk = min(1.0, max(0.0, candidate / upper))
    return {"accept": True, "risk_score": risk, "reason": "Candidate evaluated by the verifier."}
'''


def codes(source): return {error.code for error in validate_generated_verifier(source).errors}


def test_synthetic_valid_verifier_and_root_pass_without_execution():
    result = validate_generated_verifier(VALID)
    assert result.passed
    assert result.context_keys_used == ("candidate_harvest", "legal_max_harvest")
    root = Path(__file__).resolve().parents[1] / "verifiers" / "root" / "verifier.py"
    assert validate_generated_verifier(root.read_text(encoding="utf-8")).passed


@pytest.mark.parametrize("source,expected", [
    ("import os\n" + VALID, "FORBIDDEN_IMPORT"),
    (VALID.replace("candidate = context", "candidate = open('x') or context"), "FORBIDDEN_BUILTIN"),
    (VALID.replace("candidate = context", "candidate = eval('1') or context"), "FORBIDDEN_BUILTIN"),
    (VALID.replace('context["candidate_harvest"]', 'context["other_current_actions"]'), "FORBIDDEN_CONTEXT_KEY"),
    (VALID.replace('context["candidate_harvest"]', 'context["sustainability_threshold"]'), "FORBIDDEN_CONTEXT_KEY"),
    (VALID.replace('context["candidate_harvest"]', "context[some_key]"), "DYNAMIC_CONTEXT_ACCESS"),
    (VALID.replace('candidate = context["candidate_harvest"]', 'context["current_resource"] = 1\n    candidate = 1'), "CONTEXT_MUTATION"),
    ("def propose_action(context):\n    return 8\n", "MISSING_VERIFY"),
    ("def verify(context):\n    return {'accept': False, 'risk_score': 1.0, 'reason': 'Use 8 tons instead.', 'recommended_harvest': 8}\n", "INVALID_RETURN_SHAPE"),
    (VALID.replace("    return", "    while True:\n        pass\n    return"), "UNBOUNDED_LOOP"),
    ("import requests\n" + VALID, "FORBIDDEN_IMPORT"),
    ("import random\n" + VALID, "RANDOMNESS"),
    (VALID.replace("candidate = context", "print('x')\n    candidate = context"), "SIDE_EFFECT"),
    ("class Verifier:\n    pass\n" + VALID, "FORBIDDEN_TOP_LEVEL"),
    ("async def verify(context):\n    return {}\n", "MISSING_VERIFY"),
    (VALID.replace("def verify(context):", "def verify(context, env):"), "BAD_VERIFY_SIGNATURE"),
    (VALID.replace('context["candidate_harvest"]', "context.__class__"), "FORBIDDEN_ATTRIBUTE"),
])
def test_forbidden_structures_fail(source, expected):
    result = validate_generated_verifier(source)
    assert not result.passed and expected in codes(source)


def test_direct_and_mutual_recursion_fail():
    direct = "def verify(context):\n    return verify(context)\n"
    assert "RECURSION" in codes(direct)
    mutual = '''def _a():
    return _b()
def _b():
    return _a()
def verify(context):
    _a()
    return {"accept": True, "risk_score": 0.0, "reason": "Diagnostic."}
'''
    assert "RECURSION" in codes(mutual)


def test_wrong_return_shapes_and_policy_action_output_fail():
    assert "INVALID_RETURN_SHAPE" in codes("def verify(context):\n    return True\n")
    assert "POLICY_OUTPUT" in codes("def verify(context):\n    return {'accept': False, 'risk_score': 1.0, 'reason': 'Recommended harvest 8', 'recommended_harvest': 8}\n")
