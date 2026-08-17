from __future__ import annotations
from dataclasses import dataclass
from .production_training import FAILURE_SELECTION_VERSION,ProductionProtocolError
@dataclass(frozen=True,slots=True)
class EligibleFailure: parent_verifier_id:str;seed_id:int;evidence_bundle_hash:str;episode_score:float;survival_months:int;evaluation_artifact_path:str;context_schema_version:str="verifier-context-v2"
@dataclass(frozen=True,slots=True)
class FailureUsageRecord: sequence:int;parent_verifier_id:str;seed_id:int;evidence_bundle_hash:str;usage_count:int;mutation_start_id:str
class FailureUsageHistory:
 def __init__(self):self.records=[]
 def count(self,item):return sum(x.parent_verifier_id==item.parent_verifier_id and x.seed_id==item.seed_id and x.evidence_bundle_hash==item.evidence_bundle_hash for x in self.records)
 def consume_at_mutation_start(self,item,mutation_start_id):
  if any(x.mutation_start_id==mutation_start_id for x in self.records):return next(x for x in self.records if x.mutation_start_id==mutation_start_id)
  record=FailureUsageRecord(len(self.records)+1,item.parent_verifier_id,item.seed_id,item.evidence_bundle_hash,self.count(item)+1,mutation_start_id);self.records.append(record);return record
class FailureSelector:
 version=FAILURE_SELECTION_VERSION
 def select(self,parent_verifier_id,heuristic,failures,history):
  valid=[x for x in failures if x.parent_verifier_id==parent_verifier_id and x.context_schema_version=="verifier-context-v2"]
  if not valid:
   if heuristic==1:return None
   raise ProductionProtocolError("H<1 evaluated parent has no eligible failure")
  return min(valid,key=lambda x:(history.count(x),x.episode_score,x.survival_months,x.seed_id))
