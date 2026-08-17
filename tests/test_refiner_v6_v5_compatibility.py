import json
from GO.critic.prompt_v5 import parse_critic_v5
from GO.mutation.critic_v5_refiner_v6_renderer import *
from GO.refiner.prompt_v6 import build_refiner_v6_prompt,PROMPT_VERSION,OUTPUT_SCHEMA_VERSION,SYSTEM_PROMPT
V={"evidence_refs":["E1"],"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":["E1"]}],"desired_safety_properties":["REJECT_RISKY_CANDIDATES_WITHOUT_PRESCRIBING_REPLACEMENT"]}
def test_renderer_fidelity_determinism_and_no_rewrite():
 a=parse_critic_v5(json.dumps(V),("E1",));b=parse_critic_v5(json.dumps(dict(reversed(list(V.items())))),("E1",));assert render_v5_diagnosis(a)==render_v5_diagnosis(b);assert json.loads(render_v5_diagnosis(a))==V and "threshold" not in render_v5_diagnosis(a)
def test_refiner_v6_accepts_v5_object_fixture_without_static_contract_change():
 d=parse_critic_v5(json.dumps(V),("E1",)).to_dict();prompt=build_refiner_v6_prompt("def verify(context):\n return {}",d,'{"evidence":[]}');assert render_v5_diagnosis(parse_critic_v5(json.dumps(V),("E1",))) in prompt;assert "def verify(context):" in prompt and all(x in prompt for x in ("accept","risk_score","reason","candidate_harvest","No retry, repair, fallback"));assert PROMPT_VERSION=="refiner-v6-exact-verify-source" and OUTPUT_SCHEMA_VERSION=="refiner-source-envelope-v2"
def test_v6_template_identity_is_unchanged():assert "Return exactly one strict JSON object" in SYSTEM_PROMPT
