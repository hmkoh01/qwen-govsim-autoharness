import json,pytest
from GO.refiner.prompt_v6 import *
from GO.refiner.static_validator import validate_generated_verifier

VALID='def verify(context):\n    return {"accept": True, "risk_score": 0.0, "reason": "ok"}\n'
def test_valid_source_only_envelope_preserved():
 envelope=parse_refiner_v6_envelope(json.dumps({"source":VALID}));assert envelope.source==VALID
@pytest.mark.parametrize("value",[{}, {"source":VALID,"id":"x"},{"source":3}])
def test_invalid_envelope_rejected(value):
 with pytest.raises(RefinerV6EnvelopeError):parse_refiner_v6_envelope(json.dumps(value))
def test_malformed_envelope_rejected():
 with pytest.raises(RefinerV6EnvelopeError):parse_refiner_v6_envelope("{")
def test_wrong_function_is_not_repaired():
 raw=VALID.replace("verify(context)","verify_candidate(context)");parsed=parse_refiner_v6_envelope(json.dumps({"source":raw}));result=validate_generated_verifier(parsed.source)
 assert parsed.source==raw and not result.passed and any(e.code=="MISSING_VERIFY" for e in result.errors)
def test_prompt_freezes_exact_contract_and_no_fallback():
 prompt=build_refiner_v6_prompt("def verify(context): pass",{"evidence_refs":["E1"]},"{}")
 for text in ("def verify(context):","accept, risk_score, and reason","verify_candidate","Python source only","No retry, repair, fallback"):assert text in prompt

