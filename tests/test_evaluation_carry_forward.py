import copy
from pathlib import Path
import pytest
from GO.protocols.production_training import sha
from GO.protocols.production_training_v2 import *
from GO.protocols.evaluation_carry_forward import *

ROOT=Path(__file__).resolve().parents[2]
def test_mutation_only_changes_do_not_affect_equivalence():
 base=evaluation_equivalence_manifest(ROOT);a=base|{"critic_prompt_version":"v3"};b=base|{"critic_prompt_version":"v4"}
 a.pop("critic_prompt_version");b.pop("critic_prompt_version");assert sha(a)==sha(b)==evaluation_equivalence_hash(ROOT)
@pytest.mark.parametrize("path,value",[("acting_model_config_hash","different"),("train_seed_manifest_hash","different"),("inject_universalization",True),("context_schema_version","v3"),("retry_configuration",{"max_retries":4}),("episode_scoring_definition","different")])
def test_evaluation_semantic_changes_break_equivalence(path,value):
 changed=copy.deepcopy(evaluation_equivalence_manifest(ROOT));changed[path]=value;assert sha(changed)!=evaluation_equivalence_hash(ROOT)
def test_actual_root_carry_forward_passes():validate_actual_root_carry_forward(ROOT,carry_forward_certificate(ROOT))
@pytest.mark.parametrize("field,value",[("source_hash","bad"),("source_aggregate_hash","bad"),("source_failure_pool_hash","bad"),("source_evaluation_equivalence_hash","bad"),("target_evaluation_equivalence_hash","bad"),("root_verifier_id","bad")])
def test_certificate_tamper_rejected(field,value):
 cert=carry_forward_certificate(ROOT);cert[field]=value
 with pytest.raises(CarryForwardIntegrityError):validate_actual_root_carry_forward(ROOT,cert)
def test_projected_state_debits_and_resets_search_history():
 state=projected_initial_state(ROOT)
 assert (state["root_h"],state["root_n"],state["evaluations_consumed"],state["mutation_starts"],state["active_runtime_consumed_seconds"])==(.475,0,1,0,15850.547649)
 assert set(state["failure_usage"].values())=={0} and not state["v1_final_rng_carried"] and not state["v1_mutation_runtime_carried"]

