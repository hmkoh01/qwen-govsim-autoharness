import hashlib,json
from GO.refiner.prompt_v7 import parse_refiner_v7_envelope
from GO.mutation.refiner_v7_source_assembler import *
from GO.refiner.static_validator import validate_generated_verifier
def env(lines):return parse_refiner_v7_envelope(json.dumps({"source_lines":lines}))
def test_exact_deterministic_join_and_identity():
 lines=["def verify(context):","    return {\"accept\": True, \"risk_score\": 0.0, \"reason\": \"ok\"}",""];a=assemble_source_lines(env(lines));b=assemble_source_lines(env(lines));assert a==b and a.source=="\n".join(lines)+"\n" and a.source.startswith("def verify(context):\n") and a.assembled_source_sha256==hashlib.sha256(a.source.encode()).hexdigest()
def test_no_repair_preserves_model_lines():
 for lines in (["def verify(context):","      return {}"],["def verify(context):","    class X:","        pass"],["def verify(context):","    import os","    return {}"],["def verify(context):","    x=1"]):assert assemble_source_lines(env(lines)).source=="\n".join(lines)+"\n"
def test_static_equivalence_and_source_based_identity():
 source='def verify(context):\n    return {"accept": True, "risk_score": 0.0, "reason": "ok"}\n';a=assemble_source_lines(env(source.splitlines()));assert a.source==source and validate_generated_verifier(source).to_dict()==validate_generated_verifier(a.source).to_dict() and a.assembled_source_sha256==hashlib.sha256(source.encode()).hexdigest()
