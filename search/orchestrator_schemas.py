from __future__ import annotations
import hashlib
from dataclasses import asdict,dataclass
from enum import Enum
from typing import Any
from GO.critic.evidence_schemas import canonical_json

class SearchState(str,Enum):
 INITIALIZED="INITIALIZED";READY="READY";SELECTION_RECORDED="SELECTION_RECORDED";MUTATION_STARTED="MUTATION_STARTED";MUTATION_COMPLETED="MUTATION_COMPLETED";CHILD_PENDING_EVALUATION="CHILD_PENDING_EVALUATION";CHILD_EVALUATING="CHILD_EVALUATING";CHILD_EVALUATED="CHILD_EVALUATED";CHECKPOINTED="CHECKPOINTED";STOPPED_HEURISTIC_ONE="STOPPED_HEURISTIC_ONE";STOPPED_BUDGET="STOPPED_BUDGET";STOPPED_MANUAL="STOPPED_MANUAL";FAILED="FAILED"
class OrchestratorStopReason(str,Enum):
 HEURISTIC_ONE="HEURISTIC_ONE";BUDGET_EXHAUSTED="BUDGET_EXHAUSTED";NO_ELIGIBLE_NODES="NO_ELIGIBLE_NODES";NEEDS_RECOVERY="NEEDS_RECOVERY";PIPELINE_ERROR="PIPELINE_ERROR";MANUAL="MANUAL"

@dataclass(frozen=True,slots=True)
class SearchProvenance:
 root_verifier_id:str;train_seed_manifest_hash:str;evaluation_protocol_hash:str;context_schema_version:str;static_validator_version:str;sandbox_profile:str;sandbox_config_hash:str;acting_model_id:str;acting_model_digest:str;acting_model_config_hash:str;critic_model_id:str;critic_model_digest:str;critic_config_hash:str;critic_prompt_version:str;refiner_model_id:str;refiner_model_digest:str;refiner_config_hash:str;refiner_prompt_version:str;mutation_config_hash:str;selector_type:str;selector_config_hash:str;heuristic_weight:float;heuristic_definition_version:str;baseline_manifest_hash:str
 def to_dict(self):return asdict(self)
 def tree_id(self):return "sha256:"+hashlib.sha256(canonical_json(self.to_dict()).encode()).hexdigest()
 def validate(self,*,synthetic_or_legacy_test_mode=False):
  for key,value in self.to_dict().items():
   if value is None or value=="" or (isinstance(value,str) and value.lower() in {"unknown","placeholder","none"}):raise SearchProvenanceError(f"invalid provenance: {key}")
  if not synthetic_or_legacy_test_mode and self.context_schema_version!="verifier-context-v2":raise SearchProvenanceError("production search requires verifier-context-v2")
  if not synthetic_or_legacy_test_mode and self.static_validator_version!="generated-verifier-static-v2-context-v2":raise SearchProvenanceError("wrong static validator version")
  if not synthetic_or_legacy_test_mode and self.sandbox_profile!="admission":raise SearchProvenanceError("wrong sandbox profile")
  if self.heuristic_definition_version!="survival-centered-v1" or self.selector_type!="thompson" or self.heuristic_weight<=0:raise SearchProvenanceError("invalid search semantics")
class SearchProvenanceError(ValueError):pass
class SearchEvaluationIntegrityError(ValueError):pass
class SearchCheckpointIntegrityError(ValueError):pass
class SimulatedSearchCrash(RuntimeError):pass

@dataclass(frozen=True,slots=True)
class SearchBudget: max_mutation_starts:int;max_evaluations:int
@dataclass(frozen=True,slots=True)
class TrainEvaluationResult:
 evaluation_id:str;verifier_id:str;split:str;num_episodes:int;heuristic:float;mean_survival_months:float;survival_rate:float;verifier_failure_rate:float;train_seed_manifest_hash:str;evaluation_protocol_hash:str
@dataclass(frozen=True,slots=True)
class SearchStepResult:
 step_index:int;state_before:str;state_after:str;tree_hash_before:str;tree_hash_after:str;selection_decision_index:int|None;selected_parent_node_id:str|None;mutation_id:str|None;mutation_status:str|None;child_node_id:str|None;child_created:bool;child_duplicate:bool;child_noop:bool;evaluation_id:str|None;child_heuristic:float|None;stop_reason:str|None;mutation_calls:int;evaluation_calls:int;artifact_path:str
 def to_dict(self):return asdict(self)
@dataclass(frozen=True,slots=True)
class SearchRunResult:
 tree_id:str;status:str;stop_reason:str|None;steps_completed:int;mutation_starts:int;completed_mutations:int;evaluations_started:int;evaluations_completed:int;node_count:int;evaluated_node_count:int;best_train_node_id:str|None;best_train_heuristic:float|None;perfect_node_id:str|None;final_tree_hash:str;artifact_path:str
 def to_dict(self):return asdict(self)
