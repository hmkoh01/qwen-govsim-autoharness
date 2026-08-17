from __future__ import annotations
import hashlib,json,platform,time
from dataclasses import asdict
from pathlib import Path
import requests
from omegaconf import OmegaConf
from GO.critic.critic_runner import OllamaCriticClient
from GO.critic.diagnosis_schemas import CriticDiagnosis,FailureMode
from GO.critic.evidence_schemas import canonical_json
from GO.critic.prompt_view import CriticPromptView
from GO.critic.prompt_v4 import CRITIC_V4_SCHEMA,SCHEMA_VERSION,CriticV4ContractError,build_critic_v4_prompt,parse_critic_v4,SYSTEM_PROMPT as CRITIC_SYSTEM_PROMPT
from GO.refiner.prompt_v6 import REFINER_V6_SCHEMA,OUTPUT_SCHEMA_VERSION,build_refiner_v6_prompt,parse_refiner_v6_envelope,SYSTEM_PROMPT as REFINER_SYSTEM_PROMPT
from GO.refiner.schemas import GeneratedVerifierCandidate,candidate_provenance_id
from GO.refiner.static_validator import validate_generated_verifier
from GO.critic import stable_verifier_source_id
from GO.protocols.production_training_v2 import CRITIC_PROMPT_VERSION,REFINER_PROMPT_VERSION,CRITIC_V4_CONFIG_HASH,REFINER_V6_CONFIG_HASH,MUTATION_CONFIG_HASH,PROTOCOL_VERSION,production_provenance_hash
from GO.runners.run_fishery import WORKSPACE
from .pipeline import MutationPipeline
from .storage import MutationArtifactStorage

def _mid(parent,evaluation,seed,bundle):
 value={"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":production_provenance_hash(WORKSPACE),"mutation_config_hash":MUTATION_CONFIG_HASH,"parent_verifier_id":parent,"evaluation_id":evaluation,"seed_id":seed,"evidence_bundle_hash":bundle,"critic_config_hash":CRITIC_V4_CONFIG_HASH,"refiner_config_hash":REFINER_V6_CONFIG_HASH,"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION}
 return "sha256:"+hashlib.sha256(canonical_json(value).encode()).hexdigest()

class QwenCriticRunnerV4:
 def __init__(self,root):
  self.root=Path(root);cfg=dict(OmegaConf.to_container(OmegaConf.load(WORKSPACE/"GO/configs/critic.yaml").critic,resolve=True));self.config={**cfg,"prompt_version":CRITIC_PROMPT_VERSION};self.config_hash=CRITIC_V4_CONFIG_HASH;self.client=OllamaCriticClient()
 def diagnose(self,bundle,critic_run_id="generation"):
  view=CriticPromptView.from_bundle(bundle);prompt=build_critic_v4_prompt(view);ph=hashlib.sha256(prompt.encode()).hexdigest();root=self.root/critic_run_id;root.mkdir(parents=True,exist_ok=False);root.joinpath("input_bundle.json").write_text(bundle.to_json(),encoding="utf-8");root.joinpath("prompt_view.json").write_text(view.to_json(),encoding="utf-8");root.joinpath("evidence_reference_map.json").write_text(view.reference_map_json(),encoding="utf-8");root.joinpath("prompt.txt").write_text(prompt,encoding="utf-8")
  meta={"status":"started","model":self.config["model"],"think":True,"temperature":0,"prompt_version":CRITIC_PROMPT_VERSION,"output_schema_version":SCHEMA_VERSION,"critic_config_hash":self.config_hash,"critic_prompt_hash":ph,"input_bundle_hash":bundle.sha256(),"evidence_reference_map_hash":view.reference_map_hash()};raw={}
  try:
   raw=self.client.complete(system_prompt=CRITIC_SYSTEM_PROMPT,user_prompt=prompt,config=self.config,response_format=CRITIC_V4_SCHEMA);root.joinpath("raw_response.json").write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding="utf-8");content=str((raw.get("message") or {}).get("content") or "").strip();parsed=parse_critic_v4(content,view.allowed_evidence_refs);root.joinpath("semantic_payload.json").write_text(json.dumps(parsed.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
   mapped=tuple(view.reference_map_dict()[x] for x in parsed.evidence_refs);mode=FailureMode("OTHER","HIGH",1.0,mapped,"; ".join(parsed.failure_mechanisms),"Qualitative failure mechanisms remain in the parent verifier.","; ".join(parsed.desired_safety_properties));diagnosis=CriticDiagnosis("critic-diagnosis-v3",bundle.sha256(),bundle.verifier_id,parsed.rationale,(mode,),(),False,str(self.config["model"]),"500a1f067a9f",self.config_hash,CRITIC_PROMPT_VERSION);did=diagnosis.stable_id();root.joinpath("diagnosis.json").write_text(json.dumps({**diagnosis.to_dict(),"diagnosis_id":did},ensure_ascii=False,indent=2),encoding="utf-8");meta.update(status="success",diagnosis_id=did,prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),latency_ms=raw.get("client_latency_ms"),selected_refs=list(parsed.evidence_refs),numeric_policy_firewall="PASS");return diagnosis,root,meta
  except Exception as exc:
   meta.update(status="contract_error",error=f"{type(exc).__name__}: {exc}",prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),latency_ms=raw.get("client_latency_ms"),numeric_policy_firewall="FAIL_CLOSED");raise
  finally:root.joinpath("metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")

class QwenRefinerRunnerV6:
 def __init__(self,root):self.root=Path(root);cfg=dict(OmegaConf.to_container(OmegaConf.load(WORKSPACE/"GO/configs/refiner.yaml").refiner,resolve=True));self.config={**cfg,"prompt_version":REFINER_PROMPT_VERSION};self.config_hash=REFINER_V6_CONFIG_HASH
 def refine(self,value,refiner_run_id="generation"):
  root=self.root/refiner_run_id;root.mkdir(parents=True,exist_ok=False);prompt=build_refiner_v6_prompt(value.current_source,value.critic_diagnosis.to_dict(),value.prompt_view.to_json());ph=hashlib.sha256((REFINER_SYSTEM_PROMPT+prompt).encode()).hexdigest();root.joinpath("current_verifier.py").write_text(value.current_source,encoding="utf-8");root.joinpath("critic_diagnosis.json").write_text(value.critic_diagnosis.canonical_json(),encoding="utf-8");root.joinpath("prompt_view.json").write_text(value.prompt_view.to_json(),encoding="utf-8");root.joinpath("prompt.txt").write_text(prompt,encoding="utf-8");meta={"status":"started","model":self.config["model"],"think":True,"temperature":0,"prompt_version":REFINER_PROMPT_VERSION,"output_schema_version":OUTPUT_SCHEMA_VERSION,"refiner_config_hash":self.config_hash,"prompt_hash":ph,"generated_source_execution_count":0,"retry_count":0,"raw_source_modified":False};raw={}
  try:
   payload={"model":self.config["model"],"messages":[{"role":"system","content":REFINER_SYSTEM_PROMPT},{"role":"user","content":prompt}],"stream":False,"think":True,"format":REFINER_V6_SCHEMA,"options":{"temperature":0,"seed":int(self.config["seed"]),"num_predict":int(self.config["num_predict"])}};started=time.perf_counter();response=requests.post(f"{str(self.config['endpoint']).rstrip('/')}/api/chat",json=payload,timeout=float(self.config["timeout_seconds"]));response.raise_for_status();raw=response.json();raw["client_latency_ms"]=round((time.perf_counter()-started)*1000,3);root.joinpath("raw_response.json").write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding="utf-8");envelope=parse_refiner_v6_envelope(str((raw.get("message") or {}).get("content") or ""));source=envelope.source;root.joinpath("generation_envelope.json").write_text(json.dumps({"source":source},ensure_ascii=False,indent=2),encoding="utf-8");root.joinpath("candidate_verifier.py").write_bytes(source.encode());validation=validate_generated_verifier(source);vid=stable_verifier_source_id(source);did=value.critic_diagnosis.stable_id();cid=candidate_provenance_id(stable_verifier_source_id(value.current_source),did,vid,self.config_hash);candidate=GeneratedVerifierCandidate(cid,stable_verifier_source_id(value.current_source),value.prompt_view.input_bundle_hash,did,source,vid,validation.passed,tuple(asdict(e) for e in validation.errors),str(self.config["model"]),"500a1f067a9f",self.config_hash,REFINER_PROMPT_VERSION,ph,{"prompt_tokens":raw.get("prompt_eval_count"),"completion_tokens":raw.get("eval_count"),"latency_ms":raw.get("client_latency_ms"),"json_status":"valid","raw_source_modified":False});root.joinpath("candidate.json").write_text(json.dumps(candidate.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8");meta.update(status="success",verifier_id=vid,prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),latency_ms=raw.get("client_latency_ms"),envelope_status="valid",source_chars=len(source));return candidate,root,meta
  finally:root.joinpath("metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")

class MutationPipelineV2(MutationPipeline):
 def __init__(self,**kwargs):
  super().__init__(critic_runner_factory=lambda root:QwenCriticRunnerV4(root),refiner_runner_factory=lambda root:QwenRefinerRunnerV6(root),**kwargs);self.critic_hash=CRITIC_V4_CONFIG_HASH;self.refiner_hash=REFINER_V6_CONFIG_HASH
 @classmethod
 def production(cls):return cls(artifact_storage=MutationArtifactStorage.production(WORKSPACE))
 def _stable_mutation_id(self,parent_id,evaluation_id,seed_id,bundle_hash):return _mid(parent_id,evaluation_id,seed_id,bundle_hash)
