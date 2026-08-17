from pathlib import Path
import json
from GO.protocols import production_training_v2 as v2
from GO.protocols import production_training_v3 as v3
W=Path(__file__).resolve().parents[2]
def test_unchanged_evaluation_budget_search_security():
 assert v3.evaluation_equivalence_hash(W)=="46a456ee6923574e07103e457d755562f3a4558d1a1cf65211cf07e2639fae6e"==v2.evaluation_equivalence_hash(W);assert v3.BUDGET==v2.BUDGET=={"max_mutation_starts":6,"max_train_evaluations":7,"max_active_runtime_hours":48};assert v3.FAILURE_SELECTION_VERSION==v2.FAILURE_SELECTION_VERSION and v3.SELECTOR_CONFIG_HASH==v2.SELECTOR_CONFIG_HASH and v3.STATIC_VALIDATOR_VERSION==v2.STATIC_VALIDATOR_VERSION and v3.SANDBOX_CONFIG_HASH==v2.SANDBOX_CONFIG_HASH
def test_v3_delta_and_identity():
 assert v3.CRITIC_PROMPT_VERSION=="critic-v5-closed-enum-evidence-diagnosis" and v3.REFINER_PROMPT_VERSION==v2.REFINER_PROMPT_VERSION and v3.REFINER_V6_CONFIG_HASH==v2.REFINER_V6_CONFIG_HASH;assert v3.MUTATION_CONFIG_HASH!=v2.MUTATION_CONFIG_HASH;assert v3.production_tree_id(W) not in (v2.production_tree_id(W),"sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96")
def test_provenance_resolved_and_projected_reset():
 p=v3.production_provenance_manifest(W);text=json.dumps(p).lower();assert not any(x in text for x in ("tbd","unknown","placeholder","pending-hash"));s=v3.projected_initial_state(W);assert s["root_h"]==.475 and s["root_n"]==0 and set(s["failure_usage"].values())=={0} and s["evaluations_consumed"]==1 and s["mutation_starts"]==0 and s["active_runtime_consumed_seconds"]==15850.547649 and not s["v2_final_rng_carried"]
def test_v3_freeze_is_pre_execution_only():
 d=json.loads((W/"GO/protocols/fishery_synthesis_train_v3_freeze.json").read_text(encoding="utf-8"));assert d["status"]=="FROZEN_BEFORE_EXECUTION" and d["execution_blocker"]=="V3_ROOT_PRODUCTION_ADMISSION_REQUIRED" and not d["tree_initialized"] and not d["root_admission_executed"]
