from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

from omegaconf import OmegaConf

from GO.critic.critic_runner import OllamaCriticClient
from GO.critic.evidence_schemas import canonical_json
from GO.critic.prompt_v5 import (
    CRITIC_V5_SCHEMA,
    SCHEMA_VERSION,
    SYSTEM_PROMPT,
    build_critic_v5_prompt,
    parse_critic_v5,
)
from GO.critic.prompt_view import CriticPromptView
from GO.mutation.critic_v5_refiner_v6_renderer import RENDERER_VERSION, render_v5_diagnosis
from GO.protocols.production_training_v3 import (
    CRITIC_PROMPT_VERSION,
    CRITIC_V5_CONFIG_HASH,
    MUTATION_CONFIG_HASH,
    PROTOCOL_VERSION,
    REFINER_PROMPT_VERSION,
    REFINER_V6_CONFIG_HASH,
    production_provenance_hash,
)
from GO.runners.run_fishery import WORKSPACE

from .operator_v2 import QwenRefinerRunnerV6
from .pipeline import MutationPipeline
from .storage import MutationArtifactStorage


def _mid(parent, evaluation, seed, bundle):
    value = {
        "protocol_version": PROTOCOL_VERSION,
        "production_provenance_hash": production_provenance_hash(WORKSPACE),
        "mutation_config_hash": MUTATION_CONFIG_HASH,
        "parent_verifier_id": parent,
        "evaluation_id": evaluation,
        "seed_id": seed,
        "evidence_bundle_hash": bundle,
        "critic_config_hash": CRITIC_V5_CONFIG_HASH,
        "refiner_config_hash": REFINER_V6_CONFIG_HASH,
        "critic_prompt_version": CRITIC_PROMPT_VERSION,
        "renderer_version": RENDERER_VERSION,
        "refiner_prompt_version": REFINER_PROMPT_VERSION,
    }
    return "sha256:" + hashlib.sha256(canonical_json(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ProductionCriticV5Diagnosis:
    input_bundle_hash: str
    verifier_id: str
    payload: dict
    renderer_version: str
    renderer_input_hash: str
    renderer_output_hash: str

    def to_dict(self):
        return self.payload

    def canonical_json(self):
        return canonical_json(self.payload)

    def stable_id(self):
        identity = {
            "schema_version": "critic-v5-production-diagnosis-v1",
            "input_bundle_hash": self.input_bundle_hash,
            "verifier_id": self.verifier_id,
            "payload": self.payload,
            "renderer_version": self.renderer_version,
            "renderer_output_hash": self.renderer_output_hash,
        }
        return "sha256:" + hashlib.sha256(canonical_json(identity).encode()).hexdigest()


class QwenCriticRunnerV5:
    def __init__(self, root):
        self.root = Path(root)
        cfg = dict(OmegaConf.to_container(OmegaConf.load(WORKSPACE / "GO/configs/critic.yaml").critic, resolve=True))
        self.config = {**cfg, "prompt_version": CRITIC_PROMPT_VERSION}
        self.config_hash = CRITIC_V5_CONFIG_HASH
        self.client = OllamaCriticClient()

    def diagnose(self, bundle, critic_run_id="generation"):
        view = CriticPromptView.from_bundle(bundle)
        prompt = build_critic_v5_prompt(view)
        prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
        root = self.root / critic_run_id
        root.mkdir(parents=True, exist_ok=False)
        root.joinpath("input_bundle.json").write_text(bundle.to_json(), encoding="utf-8")
        root.joinpath("prompt_view.json").write_text(view.to_json(), encoding="utf-8")
        root.joinpath("evidence_reference_map.json").write_text(view.reference_map_json(), encoding="utf-8")
        root.joinpath("prompt.txt").write_text(prompt, encoding="utf-8")
        meta = {
            "status": "started", "model": self.config["model"], "think": True, "temperature": 0,
            "prompt_version": CRITIC_PROMPT_VERSION, "output_schema_version": SCHEMA_VERSION,
            "critic_config_hash": self.config_hash, "critic_prompt_hash": prompt_hash,
            "input_bundle_hash": bundle.sha256(), "evidence_reference_map_hash": view.reference_map_hash(),
            "retry_count": 0,
        }
        raw = {}
        try:
            raw = self.client.complete(system_prompt=SYSTEM_PROMPT, user_prompt=prompt, config=self.config, response_format=CRITIC_V5_SCHEMA)
            root.joinpath("raw_response.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            content = str((raw.get("message") or {}).get("content") or "").strip()
            parsed = parse_critic_v5(content, view.allowed_evidence_refs)
            payload = parsed.to_dict()
            root.joinpath("semantic_payload.json").write_text(canonical_json(payload), encoding="utf-8")
            render_started = time.perf_counter()
            rendered = render_v5_diagnosis(parsed)
            render_ms = round((time.perf_counter() - render_started) * 1000, 6)
            input_hash = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
            output_hash = hashlib.sha256(rendered.encode()).hexdigest()
            renderer = {
                "version": RENDERER_VERSION, "input_hash": input_hash, "output_hash": output_hash,
                "canonical_output": rendered, "semantic_rewrite": False, "latency_ms": render_ms,
            }
            root.joinpath("renderer.json").write_text(canonical_json(renderer), encoding="utf-8")
            diagnosis = ProductionCriticV5Diagnosis(bundle.sha256(), bundle.verifier_id, payload, RENDERER_VERSION, input_hash, output_hash)
            diagnosis_id = diagnosis.stable_id()
            root.joinpath("diagnosis.json").write_text(canonical_json({**payload, "diagnosis_id": diagnosis_id}), encoding="utf-8")
            meta.update(
                status="success", diagnosis_id=diagnosis_id, json_status="valid", contract_result="PASS",
                prompt_tokens=raw.get("prompt_eval_count"), completion_tokens=raw.get("eval_count"),
                latency_ms=raw.get("client_latency_ms"), selected_refs=list(parsed.evidence_refs),
                mechanisms=[x.mechanism for x in parsed.failure_mechanisms],
                safety_properties=list(parsed.desired_safety_properties), renderer=renderer,
            )
            return diagnosis, root, meta
        except Exception as exc:
            meta.update(
                status="contract_error", contract_result="FAIL", error=f"{type(exc).__name__}: {exc}",
                prompt_tokens=raw.get("prompt_eval_count"), completion_tokens=raw.get("eval_count"),
                latency_ms=raw.get("client_latency_ms"), json_status="invalid" if "invalid JSON" in str(exc) else "unknown_or_valid",
            )
            raise
        finally:
            root.joinpath("metadata.json").write_text(canonical_json(meta), encoding="utf-8")


class MutationPipelineV3(MutationPipeline):
    def __init__(self, **kwargs):
        super().__init__(
            critic_runner_factory=lambda root: QwenCriticRunnerV5(root),
            refiner_runner_factory=lambda root: QwenRefinerRunnerV6(root),
            **kwargs,
        )
        self.critic_hash = CRITIC_V5_CONFIG_HASH
        self.refiner_hash = REFINER_V6_CONFIG_HASH

    @classmethod
    def production(cls):
        return cls(artifact_storage=MutationArtifactStorage.production(WORKSPACE))

    def _stable_mutation_id(self, parent_id, evaluation_id, seed_id, bundle_hash):
        return _mid(parent_id, evaluation_id, seed_id, bundle_hash)
