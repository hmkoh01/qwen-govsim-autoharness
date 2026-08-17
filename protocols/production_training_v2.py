from __future__ import annotations
import hashlib,json
from pathlib import Path
from typing import Any
from GO.critic.prompt_v4 import PROMPT_VERSION as CRITIC_PROMPT_VERSION,SCHEMA_VERSION as CRITIC_SCHEMA_VERSION
from GO.refiner.prompt_v6 import PROMPT_VERSION as REFINER_PROMPT_VERSION,OUTPUT_SCHEMA_VERSION
from .production_training import (ACTING_MODEL_CONFIG,ACTING_MODEL_CONFIG_HASH,BASELINE_MANIFEST_HASH,BUDGET,BUDGET_HASH,
 CONTEXT_SCHEMA_VERSION,EVALUATION_PROTOCOL_HASH,FAILURE_SELECTION_VERSION,HEURISTIC_DEFINITION_VERSION,MODEL_DIGEST,
 ROOT_VERIFIER_ID,SANDBOX_CONFIG_HASH,SELECTOR_CONFIG,SELECTOR_CONFIG_HASH,STATIC_VALIDATOR_VERSION,TRAIN_SEED_MANIFEST_HASH,canonical_json,sha)

PROTOCOL_VERSION="fishery-synthesis-train-v2"
PREDECESSOR={"predecessor_protocol_version":"fishery-synthesis-train-v1","predecessor_tree_id":"sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","predecessor_finalization_id":"sha256:9ff595c4cb83e5f7eb4b43ae7a573f7325d06dbb51f5ae5adde1353c31e59281","predecessor_manifest_hash":"b5738649607bbc61a7a8474aa459101e750a66657afee6a3f9ddca9a4160ca97","purpose":"new experiment informed by frozen v1 failure audit"}
CHANGE_REASON_CODES=("V1_CRITIC_PRESCRIPTIVE_NUMERIC_OUTPUT","V1_REFINER_STATIC_INVALID_SOURCE","V1_REFINER_WRONG_VERIFY_FUNCTION_NAME")
STORAGE_LAYOUT_VERSION="windows-safe-v1"
ROOT_EVALUATION_ID="sha256:33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e"
ROOT_AGGREGATE_HASH="fcb3a943ae4b442b3af56cb769cc711e2d24d83e8bebc9e34519ddc97235cd8e"
ROOT_FAILURE_POOL_HASH="2786128423397a6f44defa6826269d4993a167b5439e97e3a91efd9d84125b53"
ROOT_RUNTIME_DEBIT_SECONDS=15850.547649

CRITIC_V4_CONFIG={"model":"qwen3:8b","model_digest":MODEL_DIGEST,"think":True,"temperature":0.0,"seed":0,"timeout_seconds":300,"num_predict":4096,"prompt_version":CRITIC_PROMPT_VERSION,"output_schema_version":CRITIC_SCHEMA_VERSION,"max_calls_per_mutation":1,"reprompt":False,"repair":False}
REFINER_V6_CONFIG={"model":"qwen3:8b","model_digest":MODEL_DIGEST,"think":True,"temperature":0.0,"seed":0,"timeout_seconds":300,"num_predict":8192,"prompt_version":REFINER_PROMPT_VERSION,"output_schema_version":OUTPUT_SCHEMA_VERSION,"max_calls_per_mutation":1,"reprompt":False,"repair":False,"fallback":False,"raw_source_preserved":True}
CRITIC_V4_CONFIG_HASH=sha(CRITIC_V4_CONFIG);REFINER_V6_CONFIG_HASH=sha(REFINER_V6_CONFIG)
MUTATION_CONFIG={"critic_config_hash":CRITIC_V4_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_output_schema_version":CRITIC_SCHEMA_VERSION,"refiner_config_hash":REFINER_V6_CONFIG_HASH,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_output_schema_version":OUTPUT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_config_hash":SANDBOX_CONFIG_HASH,"storage_layout_version":STORAGE_LAYOUT_VERSION,"retry_or_repair":False}
MUTATION_CONFIG_HASH=sha(MUTATION_CONFIG)

def evaluation_equivalence_manifest(workspace:Path)->dict[str,Any]:
 w=Path(workspace)
 def fh(rel):return hashlib.sha256((w/rel).read_bytes()).hexdigest()
 return {"schema_version":"evaluation-equivalence-v1","scenario":"fishery","agent_count":5,"max_rounds":12,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"acting_model_id":"qwen3:8b","acting_model_digest":MODEL_DIGEST,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"acting_think":False,"acting_temperature":0.0,"inject_universalization":False,"context_schema_version":CONTEXT_SCHEMA_VERSION,"retry_configuration":{"max_retries":3,"regeneration_by_acting_model":True},"sandbox_runtime_restrictions_hash":SANDBOX_CONFIG_HASH,"episode_scoring_definition":"normal=survival_months/12; verifier_or_system_failure=0.0","aggregate_h_definition":"mean(all 10 attempted episode scores)","terminal_semantics":["full_survival","resource_collapse","verifier_exhausted","runner_error"],"fishery_runner_hash":fh("GO/runners/run_fishery.py"),"production_evaluator_hash":fh("GO/protocols/production_training.py"),"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH}
def evaluation_equivalence_hash(workspace:Path)->str:return sha(evaluation_equivalence_manifest(workspace))

def production_provenance_manifest(workspace:Path)->dict[str,Any]:
 eq=evaluation_equivalence_hash(workspace)
 return {"protocol_version":PROTOCOL_VERSION,**PREDECESSOR,"change_reason_codes":list(CHANGE_REASON_CODES),"root_verifier_id":ROOT_VERIFIER_ID,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH,"evaluation_equivalence_hash":eq,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"acting_model_id":"qwen3:8b","acting_model_digest":MODEL_DIGEST,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"critic_model_id":"qwen3:8b","critic_model_digest":MODEL_DIGEST,"critic_config_hash":CRITIC_V4_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_output_schema_version":CRITIC_SCHEMA_VERSION,"refiner_model_id":"qwen3:8b","refiner_model_digest":MODEL_DIGEST,"refiner_config_hash":REFINER_V6_CONFIG_HASH,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_output_schema_version":OUTPUT_SCHEMA_VERSION,"mutation_config_hash":MUTATION_CONFIG_HASH,"storage_layout_version":STORAGE_LAYOUT_VERSION,"selector_type":"thompson","selector_rng_seed":0,"selector_config_hash":SELECTOR_CONFIG_HASH,"heuristic_weight":1.0,"heuristic_definition_version":HEURISTIC_DEFINITION_VERSION,"failure_selection_version":FAILURE_SELECTION_VERSION,"baseline_manifest_hash":BASELINE_MANIFEST_HASH,"budget":BUDGET,"budget_hash":BUDGET_HASH}
def production_provenance_hash(workspace:Path)->str:return sha(production_provenance_manifest(workspace))
def production_tree_id(workspace:Path)->str:return "sha256:"+production_provenance_hash(workspace)

def carry_forward_certificate(workspace:Path)->dict[str,Any]:
 eq=evaluation_equivalence_hash(workspace);identity={"schema_version":"root-evaluation-carry-forward-v1","source_protocol_version":"fishery-synthesis-train-v1","target_protocol_version":PROTOCOL_VERSION,"source_tree_id":PREDECESSOR["predecessor_tree_id"],"source_evaluation_id":ROOT_EVALUATION_ID,"root_verifier_id":ROOT_VERIFIER_ID,"source_hash":ROOT_VERIFIER_ID.removeprefix("sha256:"),"source_aggregate_hash":ROOT_AGGREGATE_HASH,"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH,"source_evaluation_equivalence_hash":eq,"target_evaluation_equivalence_hash":eq,"equivalent":True,"reuse_allowed":True,"budget_evaluation_debit":1,"budget_active_runtime_debit_seconds":ROOT_RUNTIME_DEBIT_SECONDS}
 return {**identity,"certificate_id":"sha256:"+sha(identity)}
def projected_initial_state(workspace:Path)->dict[str,Any]:
 return {"tree_id":production_tree_id(workspace),"tree_initialized":False,"root_verifier_id":ROOT_VERIFIER_ID,"source_evaluation_id":ROOT_EVALUATION_ID,"carry_forward_certificate_id":carry_forward_certificate(workspace)["certificate_id"],"root_h":.475,"root_n":0,"failure_usage":{"1000":0,"1002":0,"1003":0,"1006":0,"1007":0,"1008":0,"1009":0},"selector_selection_count":0,"selector_rng_seed":0,"v1_final_rng_carried":False,"mutation_starts":0,"mutation_budget_max":6,"evaluations_consumed":1,"evaluation_budget_max":7,"active_runtime_consumed_seconds":ROOT_RUNTIME_DEBIT_SECONDS,"v1_mutation_runtime_carried":False,"execution_blocker":"V2_ROOT_PRODUCTION_ADMISSION_REQUIRED"}
