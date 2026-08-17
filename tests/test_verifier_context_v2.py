from __future__ import annotations

import json
from dataclasses import fields
from datetime import datetime

import pytest

from GO.adapters import OllamaModelAdapter
from GO.critic.context_store import ContextStore, EvidenceIntegrityError
from GO.refiner.static_validator import ALLOWED_CONTEXT_KEYS, validate_generated_verifier
from GO.runtime import VERIFIER_CONTEXT_V2, VerifierContextV2, build_verifier_context_v2
from GO.runtime.prompt_parity import LOGGING_ONLY_FIELDS, V2_RUNTIME_FIELDS, assert_prompt_parity
from GO.sandbox.manager import CONTEXT_FIELDS
from simulation.persona.common import PersonaIdentity
from simulation.scenarios.fishing.agents.persona_v3.cognition import utils
from simulation.scenarios.fishing.agents.persona_v3.cognition.act_prompts import prompt_action_choose_amount_of_fish_to_catch


CONDITION="CONDITION_CANARY_918273";INTERNAL="INTERNAL_AGENT_CANARY_564738"
NAME="John";DATE=datetime(2024,5,6);MEMORY="PROMPT_MEMORY_CANARY";SCENARIO_MARK="You are"


class CaptureAdapter(OllamaModelAdapter):
    def __init__(self):
        super().__init__(model_name="fake",endpoint="http://unused",temperature=0,timeout_seconds=1,model_seed=0,think=False)
        self.captured=[]
    def _request(self,lm,call_type,max_tokens=None):
        self.captured=[dict(message) for message in lm.messages]
        lm.final_content="Answer: 7 tons";lm.cursor=0


def capture():
    utils.SYS_VERSION="v3";model=CaptureAdapter();identity=PersonaIdentity(INTERNAL,NAME,goals="")
    memories=[(datetime(2024,5,5),MEMORY)]
    candidate,_=prompt_action_choose_amount_of_fish_to_catch(model,identity,memories,"lake",DATE,"ignored hidden context",range(0,101),True)
    rendered="\n".join(f"{x['role']}: {x['content']}" for x in model.captured)
    scenario=utils.get_sytem_prompt(identity)
    context=build_verifier_context_v2(agent_name=NAME,current_date="2024-05-06",current_resource=100,
        legal_min_harvest=0,legal_max_harvest=100,candidate_harvest=candidate,
        retrieved_memories=(f"2024-05-05: {MEMORY}",),scenario_context=scenario)
    return rendered,context


def test_exact_rendered_harvest_prompt_parity_and_canaries():
    rendered,context=capture();assert_prompt_parity(context,rendered)
    assert "Location: lake" in rendered and "between 0-100" in rendered
    assert CONDITION not in rendered and INTERNAL not in rendered
    serialized=context.to_json();assert CONDITION not in serialized and INTERNAL not in serialized
    assert not (LOGGING_ONLY_FIELDS & set(context.to_dict()))


def test_v2_schema_hash_and_sandbox_static_allowlists():
    _,first=capture();_,second=capture()
    assert first.to_json()==second.to_json() and first.sha256()==second.sha256()
    assert set(first.to_dict())==V2_RUNTIME_FIELDS==CONTEXT_FIELDS==ALLOWED_CONTEXT_KEYS
    assert first.schema_version==VERIFIER_CONTEXT_V2
    changed_values=first.to_dict();changed_values.pop("schema_version");changed_values["retrieved_memories"]=tuple(first.retrieved_memories);changed_values["candidate_harvest"]=8
    changed=build_verifier_context_v2(**changed_values)
    assert first.base_state_sha256()==changed.base_state_sha256() and first.sha256()!=changed.sha256()


def test_context_store_versions_without_rewriting_legacy(tmp_path):
    _,context=capture();store=ContextStore(tmp_path);digest=store.put(context)
    raw=json.loads((tmp_path/f"{digest}.json").read_text());assert raw["schema_version"]==VERIFIER_CONTEXT_V2
    assert isinstance(store.get(digest,required_schema_version=VERIFIER_CONTEXT_V2),VerifierContextV2)
    legacy={"condition":"legacy","agent_id":"p","agent_name":"A","current_date":"2024-01-01","current_resource":40,
        "legal_min_harvest":0,"legal_max_harvest":40,"candidate_harvest":1,"retrieved_memories":[],"scenario_context":"legacy"}
    old=store.put(legacy)
    with pytest.raises(EvidenceIntegrityError):store.get(old,required_schema_version=VERIFIER_CONTEXT_V2)
    assert "schema_version" not in json.loads((tmp_path/f"{old}.json").read_text())


def test_removed_keys_static_fail_and_canonical_candidate_is_v2_compatible():
    for key in ("condition","agent_id"):
        result=validate_generated_verifier(f"def verify(context):\n    x=context['{key}']\n    return {{'accept': True, 'risk_score': 0.0, 'reason': 'ok'}}\n")
        assert not result.passed and any(e.code=="FORBIDDEN_CONTEXT_KEY" for e in result.errors)
    from pathlib import Path
    source=Path(__file__).resolve().parents[1]/"outputs/refiners/root_collapse_structured_refiner_attempt_3/candidate_verifier.py"
    result=validate_generated_verifier(source.read_text(encoding="utf-8"))
    assert result.passed and set(result.context_keys_used)<V2_RUNTIME_FIELDS
