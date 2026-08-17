from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

import requests
from omegaconf import OmegaConf

from GO.critic import stable_verifier_source_id
from GO.critic.critic_runner import OllamaCriticClient
from GO.critic.evidence_schemas import canonical_json
from GO.critic.prompt_v5 import CRITIC_V5_SCHEMA, SCHEMA_VERSION, SYSTEM_PROMPT, build_critic_v5_prompt, parse_critic_v5
from GO.critic.prompt_view import CriticPromptView
from GO.mutation.critic_v5_refiner_v7_renderer import RENDERER_VERSION, render_v5_diagnosis
from GO.protocols.production_training_v4 import (
    ASSEMBLER_CONFIG_HASH, ASSEMBLER_VERSION, CRITIC_PROMPT_VERSION, CRITIC_V5_CONFIG_HASH,
    MUTATION_CONFIG_HASH, PROTOCOL_VERSION, REFINER_PROMPT_VERSION, REFINER_V7_CONFIG,
    REFINER_V7_CONFIG_HASH, SOURCE_LINE_CONTRACT_HASH, production_provenance_hash,
)
from GO.refiner.prompt_v7 import OUTPUT_SCHEMA_VERSION, REFINER_V7_SCHEMA, SYSTEM_PROMPT as REFINER_SYSTEM_PROMPT, build_refiner_v7_prompt, parse_refiner_v7_envelope
from GO.refiner.schemas import GeneratedVerifierCandidate, candidate_provenance_id
from GO.refiner.static_validator import validate_generated_verifier
from GO.runners.run_fishery import WORKSPACE

from .operator_v3 import ProductionCriticV5Diagnosis
from .pipeline import MutationPipeline
from .refiner_v7_source_assembler import assemble_source_lines
from .storage import MutationArtifactStorage


def _mid(parent, evaluation, seed, bundle):
    value = {
        "protocol_version": PROTOCOL_VERSION, "production_provenance_hash": production_provenance_hash(WORKSPACE),
        "mutation_config_hash": MUTATION_CONFIG_HASH, "parent_verifier_id": parent,
        "evaluation_id": evaluation, "seed_id": seed, "evidence_bundle_hash": bundle,
        "critic_config_hash": CRITIC_V5_CONFIG_HASH, "refiner_config_hash": REFINER_V7_CONFIG_HASH,
        "critic_prompt_version": CRITIC_PROMPT_VERSION, "renderer_version": RENDERER_VERSION,
        "refiner_prompt_version": REFINER_PROMPT_VERSION, "source_line_contract_hash": SOURCE_LINE_CONTRACT_HASH,
        "assembler_version": ASSEMBLER_VERSION, "assembler_config_hash": ASSEMBLER_CONFIG_HASH,
    }
    return "sha256:" + hashlib.sha256(canonical_json(value).encode()).hexdigest()


class QwenCriticRunnerV5ForV7:
    def __init__(self, root):
        self.root = Path(root)
        cfg = dict(OmegaConf.to_container(OmegaConf.load(WORKSPACE / "GO/configs/critic.yaml").critic, resolve=True))
        self.config = {**cfg, "prompt_version": CRITIC_PROMPT_VERSION}
        self.config_hash = CRITIC_V5_CONFIG_HASH
        self.client = OllamaCriticClient()

    def diagnose(self, bundle, critic_run_id="generation"):
        view = CriticPromptView.from_bundle(bundle); prompt = build_critic_v5_prompt(view)
        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest(); root = self.root / critic_run_id
        root.mkdir(parents=True, exist_ok=False)
        root.joinpath("input_bundle.json").write_text(bundle.to_json(), encoding="utf-8")
        root.joinpath("prompt_view.json").write_text(view.to_json(), encoding="utf-8")
        root.joinpath("evidence_reference_map.json").write_text(view.reference_map_json(), encoding="utf-8")
        root.joinpath("prompt.txt").write_text(prompt, encoding="utf-8")
        meta = {"status":"started","model":self.config["model"],"think":True,"temperature":0,
                "prompt_version":CRITIC_PROMPT_VERSION,"output_schema_version":SCHEMA_VERSION,
                "critic_config_hash":self.config_hash,"critic_prompt_hash":prompt_hash,
                "input_bundle_hash":bundle.sha256(),"evidence_reference_map_hash":view.reference_map_hash(),"retry_count":0}
        raw = {}
        try:
            raw = self.client.complete(system_prompt=SYSTEM_PROMPT, user_prompt=prompt, config=self.config, response_format=CRITIC_V5_SCHEMA)
            root.joinpath("raw_response.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            content = str((raw.get("message") or {}).get("content") or "").strip(); parsed = parse_critic_v5(content, view.allowed_evidence_refs)
            payload = parsed.to_dict(); root.joinpath("semantic_payload.json").write_text(canonical_json(payload), encoding="utf-8")
            began = time.perf_counter(); rendered = render_v5_diagnosis(parsed); latency = round((time.perf_counter()-began)*1000, 6)
            input_hash = hashlib.sha256(canonical_json(payload).encode()).hexdigest(); output_hash = hashlib.sha256(rendered.encode()).hexdigest()
            renderer = {"version":RENDERER_VERSION,"input_hash":input_hash,"output_hash":output_hash,"canonical_output":rendered,"semantic_rewrite":False,"latency_ms":latency}
            root.joinpath("renderer.json").write_text(canonical_json(renderer), encoding="utf-8")
            diagnosis = ProductionCriticV5Diagnosis(bundle.sha256(), bundle.verifier_id, payload, RENDERER_VERSION, input_hash, output_hash)
            diagnosis_id = diagnosis.stable_id(); root.joinpath("diagnosis.json").write_text(canonical_json({**payload,"diagnosis_id":diagnosis_id}), encoding="utf-8")
            meta.update(status="success",diagnosis_id=diagnosis_id,json_status="valid",contract_result="PASS",
                        prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),done_reason=raw.get("done_reason"),
                        latency_ms=raw.get("client_latency_ms"),selected_refs=list(parsed.evidence_refs),
                        mechanisms=[x.mechanism for x in parsed.failure_mechanisms],safety_properties=list(parsed.desired_safety_properties),renderer=renderer)
            return diagnosis, root, meta
        except Exception as exc:
            meta.update(status="contract_error",contract_result="FAIL",error=f"{type(exc).__name__}: {exc}",
                        prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),done_reason=raw.get("done_reason"),
                        latency_ms=raw.get("client_latency_ms"),json_status="invalid" if "invalid JSON" in str(exc) else "unknown_or_valid")
            raise
        finally:
            root.joinpath("metadata.json").write_text(canonical_json(meta), encoding="utf-8")


class QwenRefinerRunnerV7:
    def __init__(self, root):
        self.root = Path(root); cfg = dict(OmegaConf.to_container(OmegaConf.load(WORKSPACE / "GO/configs/refiner.yaml").refiner, resolve=True))
        self.config = {**cfg, **{k: REFINER_V7_CONFIG[k] for k in ("model","think","temperature","seed","timeout_seconds","num_predict")}, "prompt_version":REFINER_PROMPT_VERSION}
        self.config_hash = REFINER_V7_CONFIG_HASH

    def refine(self, value, refiner_run_id="generation"):
        root = self.root / refiner_run_id; root.mkdir(parents=True, exist_ok=False)
        prompt = build_refiner_v7_prompt(value.current_source, value.critic_diagnosis.to_dict(), value.prompt_view.to_json())
        prompt_hash = hashlib.sha256((REFINER_SYSTEM_PROMPT + prompt).encode()).hexdigest()
        root.joinpath("current_verifier.py").write_text(value.current_source, encoding="utf-8")
        root.joinpath("critic_diagnosis.json").write_text(value.critic_diagnosis.canonical_json(), encoding="utf-8")
        root.joinpath("prompt_view.json").write_text(value.prompt_view.to_json(), encoding="utf-8")
        root.joinpath("prompt.txt").write_text(prompt, encoding="utf-8")
        meta = {"status":"started","model":self.config["model"],"think":True,"temperature":0,"prompt_version":REFINER_PROMPT_VERSION,
                "output_schema_version":OUTPUT_SCHEMA_VERSION,"refiner_config_hash":self.config_hash,"prompt_hash":prompt_hash,
                "retry_count":0,"repair_count":0,"fallback_count":0,"assembler_calls":0,"post_assembly_source_modification":False}
        raw = {}
        try:
            payload={"model":self.config["model"],"messages":[{"role":"system","content":REFINER_SYSTEM_PROMPT},{"role":"user","content":prompt}],
                     "stream":False,"think":True,"format":REFINER_V7_SCHEMA,"options":{"temperature":0,"seed":int(self.config["seed"]),"num_predict":int(self.config["num_predict"])}}
            began=time.perf_counter(); response=requests.post(f"{str(self.config['endpoint']).rstrip('/')}/api/chat",json=payload,timeout=float(self.config["timeout_seconds"])); response.raise_for_status()
            raw=response.json(); raw["client_latency_ms"]=round((time.perf_counter()-began)*1000,3)
            root.joinpath("raw_response.json").write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding="utf-8")
            content=str((raw.get("message") or {}).get("content") or ""); envelope=parse_refiner_v7_envelope(content)
            source_lines_json=canonical_json(list(envelope.source_lines)); root.joinpath("source_lines.json").write_text(source_lines_json,encoding="utf-8")
            assembly_started=time.perf_counter(); assembled=assemble_source_lines(envelope); assembly_ms=round((time.perf_counter()-assembly_started)*1000,6)
            source=assembled.source; root.joinpath("candidate_verifier.py").write_bytes(source.encode())
            assembly={**asdict(assembled),"terminal_newline":source.endswith("\n"),"semantic_rewrite":False,"latency_ms":assembly_ms}
            root.joinpath("assembly.json").write_text(canonical_json(assembly),encoding="utf-8")
            validation=validate_generated_verifier(source); verifier_id=stable_verifier_source_id(source); diagnosis_id=value.critic_diagnosis.stable_id()
            candidate_id=candidate_provenance_id(stable_verifier_source_id(value.current_source),diagnosis_id,verifier_id,self.config_hash)
            candidate=GeneratedVerifierCandidate(candidate_id,stable_verifier_source_id(value.current_source),value.prompt_view.input_bundle_hash,diagnosis_id,source,verifier_id,
                validation.passed,tuple(asdict(e) for e in validation.errors),str(self.config["model"]),"500a1f067a9f",self.config_hash,REFINER_PROMPT_VERSION,prompt_hash,
                {"prompt_tokens":raw.get("prompt_eval_count"),"completion_tokens":raw.get("eval_count"),"latency_ms":raw.get("client_latency_ms"),"json_status":"valid","raw_source_modified":False})
            root.joinpath("candidate.json").write_text(json.dumps(candidate.to_dict(),ensure_ascii=False,indent=2),encoding="utf-8")
            meta.update(status="success",verifier_id=verifier_id,prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),done_reason=raw.get("done_reason"),
                        latency_ms=raw.get("client_latency_ms"),json_status="valid",envelope_status="valid",line_count=assembled.line_count,
                        first_line=envelope.source_lines[0],max_line_length=max(map(len,envelope.source_lines)),embedded_cr_lf=False,extra_fields=False,
                        raw_response_hash=hashlib.sha256(content.encode()).hexdigest(),source_lines_hash=assembled.raw_source_lines_json_hash,
                        assembler_calls=1,assembler=assembly,source_chars=len(source))
            return candidate, root, meta
        except Exception as exc:
            meta.update(status="contract_error",error=f"{type(exc).__name__}: {exc}",prompt_tokens=raw.get("prompt_eval_count"),completion_tokens=raw.get("eval_count"),done_reason=raw.get("done_reason"),latency_ms=raw.get("client_latency_ms"),json_status="invalid_or_unknown")
            raise
        finally:
            root.joinpath("metadata.json").write_text(canonical_json(meta),encoding="utf-8")


class MutationPipelineV4(MutationPipeline):
    def __init__(self, **kwargs):
        super().__init__(critic_runner_factory=lambda root:QwenCriticRunnerV5ForV7(root),refiner_runner_factory=lambda root:QwenRefinerRunnerV7(root),**kwargs)
        self.critic_hash=CRITIC_V5_CONFIG_HASH; self.refiner_hash=REFINER_V7_CONFIG_HASH

    @classmethod
    def production(cls):
        return cls(artifact_storage=MutationArtifactStorage.production(WORKSPACE))

    def _stable_mutation_id(self,parent_id,evaluation_id,seed_id,bundle_hash):
        return _mid(parent_id,evaluation_id,seed_id,bundle_hash)
