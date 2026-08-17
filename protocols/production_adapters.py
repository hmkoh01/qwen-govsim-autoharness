from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from GO.critic import stable_verifier_source_id
from GO.mutation import EvaluationArtifactRef,VerifierArtifact
from GO.refiner import validate_generated_verifier
from GO.sandbox.generated_verifier import SandboxedGeneratedVerifier
from GO.mutation.bundle_loader import load_evidence_bundle
from .failure_selection import EligibleFailure
from .production_training import *

class ProductionAdapterError(ProductionProtocolError):pass
@dataclass(frozen=True,slots=True)
class ProductionEvaluationView:
 evaluation_id:str;verifier_id:str;artifact_path:str;episodes:tuple[SeedEpisodeResult,...];eligible_failures:tuple[EligibleFailure,...]
class ProductionEvaluationAdapter:
 def resolve(self,path:Path,expected_verifier_id:str)->ProductionEvaluationView:
  root=Path(path);aggregate=json.loads((root/"aggregate.json").read_text());episodes_raw=[json.loads(x) for x in (root/"episode_results.jsonl").read_text().splitlines() if x]
  if aggregate.get("verifier_id")!=expected_verifier_id or aggregate.get("split")!="train" or aggregate.get("train_seed_manifest_hash")!=TRAIN_SEED_MANIFEST_HASH or aggregate.get("evaluation_protocol_hash")!=EVALUATION_PROTOCOL_HASH:raise ProductionAdapterError("evaluation aggregate provenance mismatch")
  try:
   episodes=tuple(SeedEpisodeResult(
    int(x["seed_id"]),str(x["verifier_id"]),float(x["episode_score"]),int(x["survival_months"]),str(x["terminal_reason"]),
    str(x.get("context_schema_version",aggregate.get("context_schema_version"))),str(x.get("source_hash",aggregate.get("source_hash"))),
    str(x.get("model_config_hash",aggregate.get("acting_model_config_hash"))),str(x.get("evaluation_protocol_hash",aggregate.get("evaluation_protocol_hash")))) for x in episodes_raw)
   aggregate_train(expected_verifier_id,list(episodes))
  except (TypeError,ProductionProtocolError) as exc:
   raise ProductionAdapterError("episode provenance or completeness mismatch") from exc
  failures=[];pool_path=root/"failure_pool.json"
  failure_rows=json.loads(pool_path.read_text(encoding="utf-8")).get("entries",[]) if pool_path.is_file() else aggregate.get("eligible_failures",[])
  for x in failure_rows:
   failure=EligibleFailure(**{k:x[k] for k in ("parent_verifier_id","seed_id","evidence_bundle_hash","episode_score","survival_months","evaluation_artifact_path","context_schema_version")})
   if failure.context_schema_version!=CONTEXT_SCHEMA_VERSION:raise ProductionAdapterError("V1 failure evidence forbidden")
   failures.append(failure)
  return ProductionEvaluationView(aggregate["evaluation_id"],expected_verifier_id,str(root),episodes,tuple(failures))
class ProductionVerifierArtifactAdapter:
 def resolve(self,node,approval_path:Path)->VerifierArtifact:
  source_path=Path(node.source_artifact_ref);approval=json.loads(Path(approval_path).read_text(encoding="utf-8"))
  if not source_path.exists():raise ProductionAdapterError("source missing")
  source=source_path.read_text(encoding="utf-8");actual=stable_verifier_source_id(source)
  if actual!=node.verifier_id or approval.get("verifier_id")!=actual:raise ProductionAdapterError("source/verifier identity mismatch")
  if approval.get("source_sha256")!=actual.removeprefix("sha256:") or approval.get("certification_status")!="APPROVED":raise ProductionAdapterError("approved source binding missing")
  if approval.get("schema_version")!="production-verifier-admission-v1" or approval.get("protocol_version")!=PROTOCOL_VERSION or approval.get("production_provenance_hash")!=PRODUCTION_PROVENANCE_HASH or approval.get("production_tree_id")!=PRODUCTION_TREE_ID:raise ProductionAdapterError("production protocol approval mismatch")
  if approval.get("context_schema_version")!=CONTEXT_SCHEMA_VERSION:raise ProductionAdapterError("production context approval mismatch")
  identity={"verifier_id":actual,"source_sha256":actual.removeprefix("sha256:"),"protocol_version":PROTOCOL_VERSION,
   "production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"context_schema_version":CONTEXT_SCHEMA_VERSION,
   "static_validator_version":STATIC_VALIDATOR_VERSION,"static_validation_report_hash":approval.get("static_validation_report_hash"),
   "sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,
   "sandbox_validation_report_hash":approval.get("sandbox_validation_report_hash")}
  if not all(isinstance(identity[k],str) and identity[k] for k in ("static_validation_report_hash","sandbox_validation_report_hash")) or approval.get("admission_id")!="sha256:"+sha(identity):raise ProductionAdapterError("admission identity mismatch")
  static=validate_generated_verifier(source)
  if not static.passed or approval.get("static_validator_version")!=STATIC_VALIDATOR_VERSION or approval.get("static_validation_passed") is not True:raise ProductionAdapterError("V2 static approval missing")
  if approval.get("sandbox_profile")!="admission" or approval.get("sandbox_config_hash")!=SANDBOX_CONFIG_HASH or approval.get("sandbox_validation_passed") is not True:raise ProductionAdapterError("sandbox admission approval missing")
  return VerifierArtifact(actual,source,str(source_path),approval.get("parent_verifier_id"),"passed","admission_passed",{"context_schema_version":CONTEXT_SCHEMA_VERSION,"mutation_id":approval.get("mutation_id"),"approval_path":str(approval_path)})
class ProtocolBoundVerifierArtifactAdapter:
 def __init__(self,*,protocol_version,provenance_hash,tree_id,context_schema_version,static_validator_version,sandbox_config_hash):
  self.protocol_version=protocol_version;self.provenance_hash=provenance_hash;self.tree_id=tree_id;self.context_schema_version=context_schema_version;self.static_validator_version=static_validator_version;self.sandbox_config_hash=sandbox_config_hash
 def resolve(self,node,approval_path:Path)->VerifierArtifact:
  source_path=Path(node.source_artifact_ref);approval=json.loads(Path(approval_path).read_text(encoding="utf-8"))
  if not source_path.exists():raise ProductionAdapterError("source missing")
  source=source_path.read_text(encoding="utf-8");actual=stable_verifier_source_id(source)
  if actual!=node.verifier_id or approval.get("verifier_id")!=actual or approval.get("source_sha256")!=actual.removeprefix("sha256:"):raise ProductionAdapterError("source/verifier identity mismatch")
  expected={"schema_version":"production-verifier-admission-v1","protocol_version":self.protocol_version,"production_provenance_hash":self.provenance_hash,"production_tree_id":self.tree_id,"context_schema_version":self.context_schema_version,"static_validator_version":self.static_validator_version,"sandbox_profile":"admission","sandbox_config_hash":self.sandbox_config_hash,"static_validation_passed":True,"sandbox_validation_passed":True,"certification_status":"APPROVED"}
  if any(approval.get(k)!=v for k,v in expected.items()):raise ProductionAdapterError("production protocol approval mismatch")
  identity={"verifier_id":actual,"source_sha256":actual.removeprefix("sha256:"),"protocol_version":self.protocol_version,"production_provenance_hash":self.provenance_hash,"production_tree_id":self.tree_id,"context_schema_version":self.context_schema_version,"static_validator_version":self.static_validator_version,"static_validation_report_hash":approval.get("static_validation_report_hash"),"sandbox_profile":"admission","sandbox_config_hash":self.sandbox_config_hash,"sandbox_validation_report_hash":approval.get("sandbox_validation_report_hash")}
  if approval.get("admission_id")!="sha256:"+sha(identity):raise ProductionAdapterError("admission identity mismatch")
  static=validate_generated_verifier(source)
  if not static.passed:raise ProductionAdapterError("static approval no longer valid")
  return VerifierArtifact(actual,source,str(source_path),approval.get("parent_verifier_id"),"passed","admission_passed",{"context_schema_version":self.context_schema_version,"mutation_id":approval.get("mutation_id"),"approval_path":str(approval_path)})
@dataclass(frozen=True,slots=True)
class ProductionSandboxedVerifierFactory:
 source_path:Path;expected_verifier_id:str;sandbox_config_path:Path;admission_path:Path
 verifier_type:str="sandboxed_generated"
 @property
 def verifier_id(self):return self.expected_verifier_id
 def create(self):
  node=type("ProductionNode",(),{"source_artifact_ref":str(self.source_path),"verifier_id":self.expected_verifier_id})()
  artifact=ProductionVerifierArtifactAdapter().resolve(node,self.admission_path)
  value=SandboxedGeneratedVerifier(artifact.source,artifact.verifier_id,config_path=self.sandbox_config_path)
  value.sandbox_validation_artifact=str(self.admission_path);value.production_admission_id=json.loads(self.admission_path.read_text(encoding="utf-8"))["admission_id"]
  return value.start()
 def configure(self,cfg):
  cfg.experiment.condition="production_root_train_v1";cfg.fishery.env.inject_universalization=False
  cfg.verifier.enabled=True;cfg.verifier.type=self.verifier_type;cfg.verifier.max_retries=3
@dataclass(frozen=True,slots=True)
class ProductionMutationInput: parent:VerifierArtifact;evaluation_ref:EvaluationArtifactRef;seed_id:int;selected_failure_seed:int;evidence_bundle_hash:str
class ProductionMutationInputAdapter:
 def build(self,parent:VerifierArtifact,evaluation:ProductionEvaluationView,failure:EligibleFailure)->ProductionMutationInput:
  if parent.verifier_id!=evaluation.verifier_id or failure.parent_verifier_id!=parent.verifier_id or failure.context_schema_version!=CONTEXT_SCHEMA_VERSION:raise ProductionAdapterError("mutation input provenance mismatch")
  root=Path(evaluation.artifact_path);candidates=[root/"evidence"/f"seed_{failure.seed_id}"/"critic_evidence_bundle.json",root/"critic_evidence"/f"bundle_{failure.evidence_bundle_hash}.json"]
  bundle_path=next((x for x in candidates if x.is_file()),None)
  if bundle_path is None:raise ProductionAdapterError("production evidence bundle is missing")
  bundle=load_evidence_bundle(bundle_path,required_context_schema_version=CONTEXT_SCHEMA_VERSION)
  if bundle.sha256()!=failure.evidence_bundle_hash or bundle.verifier_id!=parent.verifier_id or bundle.split!="train" or not bundle.eligible_for_critic:raise ProductionAdapterError("production evidence bundle provenance mismatch")
  ref=EvaluationArtifactRef(evaluation.evaluation_id,evaluation.artifact_path,"train",True,bundle.terminal_reason,12,False,str(bundle_path))
  return ProductionMutationInput(parent,ref,failure.seed_id,failure.seed_id,failure.evidence_bundle_hash)
@dataclass(frozen=True,slots=True)
class SeedResumeState: verifier_id:str;source_hash:str;completed_seeds:tuple[int,...];model_config_hash:str;evaluation_protocol_hash:str;context_schema_version:str
def next_resume_seed(state:SeedResumeState)->int|None:
 if state.model_config_hash!=ACTING_MODEL_CONFIG_HASH or state.evaluation_protocol_hash!=EVALUATION_PROTOCOL_HASH or state.context_schema_version!=CONTEXT_SCHEMA_VERSION or state.source_hash!=state.verifier_id.removeprefix("sha256:"):raise ProductionAdapterError("seed checkpoint provenance mismatch")
 if state.completed_seeds!=TRAIN_SEEDS[:len(state.completed_seeds)]:raise ProductionAdapterError("completed seeds are not a canonical prefix")
 return TRAIN_SEEDS[len(state.completed_seeds)] if len(state.completed_seeds)<10 else None
