import json,pytest
from GO.critic.prompt_v5 import *
VALID={"evidence_refs":["E1"],"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":["E1"]}],"desired_safety_properties":["INCREASE_CONSERVATISM_WHEN_DEPLETION_RISK_IS_VISIBLE"]}
def parse(x):return parse_critic_v5(json.dumps(x),tuple(f"E{i}" for i in range(1,6)))
def test_positive_single_and_multiple():
 assert parse(VALID).to_dict()==VALID
 v={"evidence_refs":["E1","E2"],"failure_mechanisms":[{"mechanism":"RESOURCE_DEPLETION_RISK","evidence_refs":["E1"]},{"mechanism":"INSUFFICIENT_CONSERVATISM","evidence_refs":["E2"]}],"desired_safety_properties":["ADAPT_DECISION_TO_PROMPT_VISIBLE_RESOURCE_STATE","PRESERVE_VALID_LOW_RISK_CANDIDATES"]};assert parse(v).to_dict()==v
@pytest.mark.parametrize("change",[
 lambda x:x.update(threshold=10),lambda x:x.update(recommendation="reject above 10"),lambda x:x["failure_mechanisms"][0].update(mechanism="REJECT_ABOVE_10"),lambda x:x.update(desired_safety_properties=["cap harvest at 20%"]),lambda x:x.update(rationale="free form"),lambda x:x.update(score=1)])
def test_numeric_and_free_form_are_structurally_impossible(change):
 x=json.loads(json.dumps(VALID));change(x)
 with pytest.raises(CriticV5ContractError):parse(x)
@pytest.mark.parametrize("value",[
 {**VALID,"evidence_refs":["E6"]},{**VALID,"evidence_refs":["E1","E1"]},{**VALID,"evidence_refs":[]},{**VALID,"evidence_refs":["E1"],"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":["E2"]}]},{**VALID,"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":[]}]},{**VALID,"failure_mechanisms":[VALID["failure_mechanisms"][0],VALID["failure_mechanisms"][0]]},{**VALID,"evidence_refs":["E1","E2","E3","E4","E5","E1"]}])
def test_evidence_and_cardinality_fail_closed(value):
 with pytest.raises(CriticV5ContractError):parse(value)
def test_invalid_or_markdown_json_not_repaired():
 for text in ("{bad",'```json\n'+json.dumps(VALID)+'\n```'):
  with pytest.raises(CriticV5ContractError):parse_critic_v5(text,("E1",))
def test_schema_has_only_closed_fields_and_e_digits_are_valid():
 assert set(CRITIC_V5_SCHEMA["properties"])=={"evidence_refs","failure_mechanisms","desired_safety_properties"};assert parse(VALID).evidence_refs==("E1",)
