import json,pytest
from GO.critic.prompt_v4 import *

def doc(text="Repeated aggressive extraction preceded collapse",refs=("E1","E2")):
 return json.dumps({"evidence_refs":list(refs),"failure_mechanisms":[text],"desired_safety_properties":["React conservatively to depletion risk"],"rationale":"The cited evidence supports this qualitative diagnosis"})
def test_qualitative_diagnosis_passes():assert parse_critic_v4(doc(),("E1","E2")).evidence_refs==("E1","E2")
@pytest.mark.parametrize("text",["reject above 20","cap at 25%","candidate <= legal_max / 5"])
def test_numeric_policy_fails(text):
 with pytest.raises(CriticV4ContractError):parse_critic_v4(doc(text),("E1","E2"))
def test_unknown_ref_fails():
 with pytest.raises(CriticV4ContractError):parse_critic_v4(doc(refs=("E6",)),("E1","E2"))
def test_duplicate_ref_fails():
 with pytest.raises(CriticV4ContractError):parse_critic_v4(doc(refs=("E1","E1")),("E1",))
def test_no_ref_fails():
 with pytest.raises(CriticV4ContractError):parse_critic_v4(doc(refs=()),("E1",))
def test_reference_digits_are_not_numeric_policy():assert parse_critic_v4(doc(refs=("E1",)),("E1",))

