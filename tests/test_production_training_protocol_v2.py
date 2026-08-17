import json
from pathlib import Path
from GO.protocols import production_training as v1
from GO.protocols.production_training_v2 import *
from GO.tools.freeze_production_protocol_v2 import freeze

ROOT=Path(__file__).resolve().parents[2]
def test_v2_is_new_protocol_with_fixed_predecessor():
 assert PROTOCOL_VERSION=="fishery-synthesis-train-v2" and PREDECESSOR["predecessor_tree_id"]==v1.PRODUCTION_TREE_ID
def test_only_mutation_operator_versions_change():
 p=production_provenance_manifest(ROOT)
 assert p["evaluation_protocol_hash"]==v1.EVALUATION_PROTOCOL_HASH and p["failure_selection_version"]==v1.FAILURE_SELECTION_VERSION
 assert p["static_validator_version"]==v1.STATIC_VALIDATOR_VERSION and p["sandbox_config_hash"]==v1.SANDBOX_CONFIG_HASH
 assert p["selector_config_hash"]==v1.SELECTOR_CONFIG_HASH and p["budget"]==v1.BUDGET
 assert MUTATION_CONFIG_HASH!=v1.production_provenance_manifest()["mutation_config_hash"]
def test_v2_tree_is_distinct_and_fully_resolved():
 text=json.dumps(production_provenance_manifest(ROOT)).lower();assert production_tree_id(ROOT)!=v1.PRODUCTION_TREE_ID
 assert all(x not in text for x in ("tbd","unknown","placeholder"))
def test_freeze_is_idempotent_and_execution_blocked():
 first=freeze(ROOT);second=freeze(ROOT);assert first==second
 assert first["status"]=="FROZEN_BEFORE_EXECUTION" and first["execution_blocker"]=="V2_ROOT_PRODUCTION_ADMISSION_REQUIRED"
 assert not first["tree_initialized"] and not first["root_admission_executed"]
def test_selector_fresh_seed_and_equal_budget():
 p=production_provenance_manifest(ROOT);state=projected_initial_state(ROOT)
 assert p["selector_rng_seed"]==0 and state["selector_selection_count"]==0 and state["mutation_budget_max"]==6 and state["evaluation_budget_max"]==7
