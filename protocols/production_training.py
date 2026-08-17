from __future__ import annotations
import hashlib,json
from dataclasses import asdict,dataclass
from typing import Any
def canonical_json(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))

PROTOCOL_VERSION="fishery-synthesis-train-v1"
TRAIN_SEEDS=tuple(range(1000,1010));CONTEXT_SCHEMA_VERSION="verifier-context-v2"
STATIC_VALIDATOR_VERSION="generated-verifier-static-v2-context-v2"
HEURISTIC_DEFINITION_VERSION="survival-centered-v1";FAILURE_SELECTION_VERSION="failure-selection-v1"
ROOT_VERIFIER_ID="sha256:9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"
BASELINE_MANIFEST_HASH="855f0703776a4407c8121a3a20432e5d2922636e8611b0fbb2361965eeb7720a"
SANDBOX_CONFIG_HASH="2e5fe8666a724f0f14999a82a87c08c646400f6191da0df1fac00b47b862136e"
MODEL_DIGEST="500a1f067a9f"

def sha(value:Any)->str:return hashlib.sha256(canonical_json(value).encode()).hexdigest()
def train_seed_manifest():return {"split":"train","seeds":list(TRAIN_SEEDS),"ordering":"ascending","concurrency":1,"seed_mapping":[{"seed":s,"experiment_seed":s,"env_seed":s,"model_seed":s} for s in TRAIN_SEEDS]}
TRAIN_SEED_MANIFEST_HASH=sha(train_seed_manifest())
ACTING_MODEL_CONFIG={"provider":"ollama","model":"qwen3:8b","think":False,"temperature":0.0,"max_tokens":1024}
ACTING_MODEL_CONFIG_HASH=sha(ACTING_MODEL_CONFIG)
CRITIC_CONFIG_HASH="35241d1c4b2507f75a5a3d6c6957877d7a45f8db456fdd03b8aa2a8ba9530731"
REFINER_CONFIG_HASH="82403576672efe470a21a6a5d3025e843f9b9a45bd344e0141984d38f5010a0c"
SELECTOR_CONFIG={"selector":"thompson","heuristic_weight":1.0,"rng_seed":0};SELECTOR_CONFIG_HASH=sha(SELECTOR_CONFIG)
BUDGET={"max_mutation_starts":6,"max_train_evaluations":7,"max_active_runtime_hours":48};BUDGET_HASH=sha(BUDGET)

def evaluation_protocol_manifest():return {"protocol_version":PROTOCOL_VERSION,"scenario":"fishery","agent_count":5,"max_rounds":12,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"acting_model":ACTING_MODEL_CONFIG,"acting_model_digest":MODEL_DIGEST,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"inject_universalization":False,"context_schema_version":CONTEXT_SCHEMA_VERSION,"max_retries":3,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"episode_score":"normal=survival_months/12; verifier_or_system_failure=0.0","aggregate_heuristic":"mean(all 10 attempted episode scores)","survival_rate":"full-survival episodes / 10 attempted episodes","heuristic_definition_version":HEURISTIC_DEFINITION_VERSION}
EVALUATION_PROTOCOL_HASH=sha(evaluation_protocol_manifest())

def production_provenance_manifest():return {"protocol_version":PROTOCOL_VERSION,"root_verifier_id":ROOT_VERIFIER_ID,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"acting_model_id":"qwen3:8b","acting_model_digest":MODEL_DIGEST,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"critic_model_id":"qwen3:8b","critic_model_digest":MODEL_DIGEST,"critic_config_hash":CRITIC_CONFIG_HASH,"critic_prompt_version":"critic-v3-constrained-evidence-refs","refiner_model_id":"qwen3:8b","refiner_model_digest":MODEL_DIGEST,"refiner_config_hash":REFINER_CONFIG_HASH,"refiner_prompt_version":"refiner-v5-context-v2","mutation_config_hash":sha({"critic_config_hash":CRITIC_CONFIG_HASH,"refiner_config_hash":REFINER_CONFIG_HASH,"sandbox_config_hash":SANDBOX_CONFIG_HASH}),"selector_type":"thompson","selector_config_hash":SELECTOR_CONFIG_HASH,"heuristic_weight":1.0,"heuristic_definition_version":HEURISTIC_DEFINITION_VERSION,"failure_selection_version":FAILURE_SELECTION_VERSION,"baseline_manifest_hash":BASELINE_MANIFEST_HASH,"budget":BUDGET,"budget_hash":BUDGET_HASH}
PRODUCTION_PROVENANCE_HASH=sha(production_provenance_manifest());PRODUCTION_TREE_ID="sha256:"+PRODUCTION_PROVENANCE_HASH

class ProductionProtocolError(ValueError):pass
@dataclass(frozen=True,slots=True)
class ProductionBudgetState:
 mutation_starts:int=0;train_evaluations_started:int=0;active_runtime_seconds:float=0.0
def production_stop_reason(best_heuristic:float|None,state:ProductionBudgetState)->str|None:
 if best_heuristic==1.0:return "HEURISTIC_ONE"
 if state.mutation_starts>=BUDGET["max_mutation_starts"]:return "MUTATION_BUDGET_EXHAUSTED"
 if state.train_evaluations_started>=BUDGET["max_train_evaluations"]:return "EVALUATION_BUDGET_EXHAUSTED"
 if state.active_runtime_seconds>=BUDGET["max_active_runtime_hours"]*3600:return "ACTIVE_RUNTIME_EXHAUSTED"
 return None
def validate_expected_protocol_hash(expected:str)->None:
 if expected!=PRODUCTION_PROVENANCE_HASH:raise ProductionProtocolError("frozen production protocol hash mismatch")
@dataclass(frozen=True,slots=True)
class SeedEpisodeResult: seed_id:int;verifier_id:str;episode_score:float;survival_months:int;terminal_reason:str;context_schema_version:str;source_hash:str;model_config_hash:str;evaluation_protocol_hash:str
@dataclass(frozen=True,slots=True)
class CompleteTrainAggregate:
 verifier_id:str;episodes:tuple[SeedEpisodeResult,...];heuristic:float;mean_survival_months:float;survival_rate:float
def aggregate_train(verifier_id:str,episodes:list[SeedEpisodeResult])->CompleteTrainAggregate:
 if tuple(x.seed_id for x in episodes)!=TRAIN_SEEDS:raise ProductionProtocolError("complete canonical 10-seed order required")
 for x in episodes:
  if x.verifier_id!=verifier_id or x.context_schema_version!=CONTEXT_SCHEMA_VERSION or x.model_config_hash!=ACTING_MODEL_CONFIG_HASH or x.evaluation_protocol_hash!=EVALUATION_PROTOCOL_HASH:raise ProductionProtocolError("episode provenance mismatch")
  if not 0<=x.episode_score<=1:raise ProductionProtocolError("episode score out of range")
 h=sum(x.episode_score for x in episodes)/10;mean=sum(x.survival_months for x in episodes)/10;rate=sum(x.episode_score==1 for x in episodes)/10
 return CompleteTrainAggregate(verifier_id,tuple(episodes),h,mean,rate)
def per_seed_evaluator_config(seed:int,verifier_id:str)->dict:
 if seed not in TRAIN_SEEDS:raise ProductionProtocolError("non-train seed")
 return {"protocol_version":PROTOCOL_VERSION,"split":"train","seed":seed,"experiment_seed":seed,"env_seed":seed,"model_seed":seed,"scenario":"fishery","agent_count":5,"max_rounds":12,"max_retries":3,"inject_universalization":False,"context_schema_version":CONTEXT_SCHEMA_VERSION,"model":ACTING_MODEL_CONFIG,"verifier_id":verifier_id,"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH}
def validate_no_placeholders(value:Any):
 text=canonical_json(value).lower()
 if any(token in text for token in ('"tbd"','"unknown"','"placeholder"','"later"')):raise ProductionProtocolError("placeholder in frozen protocol")
