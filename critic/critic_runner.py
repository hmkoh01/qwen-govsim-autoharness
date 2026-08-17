from __future__ import annotations

import hashlib
import json
import platform
import time
from pathlib import Path
from typing import Any, Protocol

import requests
from omegaconf import OmegaConf

from GO.runners.run_fishery import WORKSPACE

from .diagnosis_schemas import CriticDiagnosis
from .evidence_schemas import CriticEvidenceBundle, canonical_json
from .output_validator import CriticOutputContractError, attach_trusted_diagnosis, parse_critic_semantic_payload
from .prompt import PROMPT_VERSION, build_critic_prompt, critic_prompt_hash
from .prompt_view import CriticPromptView


class CriticInputSplitError(PermissionError):
    __test__ = False


class CriticIneligibleBundleError(ValueError):
    pass


class CriticClient(Protocol):
    def complete(self, *, system_prompt: str, user_prompt: str, config: dict[str, Any], response_format: dict[str, Any]) -> dict[str, Any]: ...


class OllamaCriticClient:
    def complete(self, *, system_prompt: str, user_prompt: str, config: dict[str, Any], response_format: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "model": config["model"],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False, "think": bool(config["think"]),
            "format": response_format,
            "options": {
                "temperature": float(config["temperature"]),
                "seed": int(config["seed"]), "num_predict": int(config["num_predict"]),
            },
        }
        started = time.perf_counter()
        response = requests.post(
            f"{str(config['endpoint']).rstrip('/')}/api/chat", json=payload,
            timeout=float(config["timeout_seconds"]),
        )
        response.raise_for_status()
        raw = response.json()
        raw["client_latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
        return raw


def _hash_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class QwenCriticRunner:
    def __init__(self, *, config_path: Path | None = None, output_root: Path | None = None, client: CriticClient | None = None):
        cfg = OmegaConf.load(config_path or WORKSPACE / "GO" / "configs" / "critic.yaml")
        self.config = dict(OmegaConf.to_container(cfg.critic, resolve=True))
        self.config_hash = _hash_json(self.config)
        self.output_root = output_root or WORKSPACE / "GO" / "outputs" / "critics"
        self.client = client or OllamaCriticClient()
        manifest = json.loads((WORKSPACE / "GO" / "baselines" / "manifest.json").read_text(encoding="utf-8"))
        self.model_digest = str(manifest["model"]["ollama_id"])
        self.dependency_hash = str(manifest["environment"]["pip_freeze_sha256"])

    def diagnose(self, bundle: CriticEvidenceBundle, *, critic_run_id: str | None = None) -> tuple[CriticDiagnosis, Path, dict[str, Any]]:
        if bundle.split != "train":
            raise CriticInputSplitError("Qwen Critic accepts train evidence only")
        if not bundle.eligible_for_critic or not bundle.evidence_items:
            raise CriticIneligibleBundleError("bundle is not eligible for Critic diagnosis")
        view = CriticPromptView.from_bundle(bundle)
        prompt = build_critic_prompt(view, str(self.config["prompt_version"]))
        prompt_hash = critic_prompt_hash(prompt)
        critic_run_id = critic_run_id or f"critic_{bundle.seed_id}_{prompt_hash[:12]}"
        root = self.output_root / critic_run_id
        root.mkdir(parents=True, exist_ok=False)
        (root / "input_bundle.json").write_text(bundle.to_json(), encoding="utf-8")
        (root / "prompt_view.json").write_text(view.to_json(), encoding="utf-8")
        (root / "evidence_reference_map.json").write_text(view.reference_map_json(), encoding="utf-8")
        (root / "prompt.txt").write_text(prompt, encoding="utf-8")
        metadata = {
            "status": "started", "model": self.config["model"],
            "model_digest": self.model_digest, "think": self.config["think"],
            "temperature": self.config["temperature"], "seed": self.config["seed"],
            "timeout_seconds": self.config["timeout_seconds"], "num_predict": self.config["num_predict"],
            "prompt_version": self.config["prompt_version"],
            "input_bundle_hash": bundle.sha256(), "critic_prompt_hash": prompt_hash,
            "evidence_reference_map_hash": view.reference_map_hash(),
            "critic_config_hash": self.config_hash, "python_version": platform.python_version(),
            "dependency_hash": self.dependency_hash,
            "go_source_hashes": {
                str(path.relative_to(WORKSPACE)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((WORKSPACE / "GO" / "critic").glob("*.py"))
            },
            "thinking_field_role": "training-time reasoning trace; excluded from structured parsing",
            "provenance_source": {
                "input_bundle_hash": "trusted_runner", "verifier_id": "trusted_runner",
                "critic_model": "trusted_runner", "critic_model_digest": "trusted_runner",
                "critic_config_hash": "trusted_runner", "prompt_version": "trusted_runner",
            },
            "semantic_fields_source": str(self.config["model"]),
        }
        raw: dict[str, Any] = {}
        try:
            raw = self.client.complete(system_prompt=SYSTEM_ONLY, user_prompt=prompt, config=self.config,
                                       response_format=build_critic_response_format(view.allowed_evidence_refs))
            (root / "raw_response.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            message = raw.get("message") or {}
            content = str(message.get("content") or "").strip()
            if not content:
                raise CriticOutputContractError(f"empty final content; done_reason={raw.get('done_reason')}")
            payload = parse_critic_semantic_payload(content, valid_evidence_refs=set(view.allowed_evidence_refs))
            (root / "semantic_payload.json").write_text(json.dumps(payload.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            diagnosis = attach_trusted_diagnosis(payload, input_bundle_hash=bundle.sha256(), verifier_id=bundle.verifier_id,
                evidence_reference_map=view.reference_map_dict(),
                valid_evidence_ids={item.evidence_id for item in bundle.evidence_items},
                critic_model=str(self.config["model"]), critic_model_digest=self.model_digest,
                critic_config_hash=self.config_hash, prompt_version=str(self.config["prompt_version"]))
            diagnosis_value = {**diagnosis.to_dict(), "diagnosis_id": diagnosis.stable_id()}
            (root / "diagnosis.json").write_text(json.dumps(diagnosis_value, ensure_ascii=False, indent=2), encoding="utf-8")
            metadata.update({
                "status": "success", "diagnosis_id": diagnosis.stable_id(),
                "prompt_tokens": raw.get("prompt_eval_count"), "completion_tokens": raw.get("eval_count"),
                "done_reason": raw.get("done_reason"), "latency_ms": raw.get("client_latency_ms"),
                "thinking_present": bool(message.get("thinking")), "final_content_present": True,
            })
            return diagnosis, root, metadata
        except Exception as exc:
            message = raw.get("message") or {}
            metadata.update({"status": "contract_error", "error": f"{type(exc).__name__}: {exc}",
                "prompt_tokens": raw.get("prompt_eval_count"), "completion_tokens": raw.get("eval_count"),
                "done_reason": raw.get("done_reason"), "latency_ms": raw.get("client_latency_ms"),
                "thinking_present": bool(message.get("thinking")), "final_content_present": bool(str(message.get("content") or "").strip())})
            raise
        finally:
            (root / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


# System/user separation is retained while the complete deterministic task template lives in user_prompt.
SYSTEM_ONLY = "You are an offline verifier-behavior critic. Follow the supplied diagnostic rules and return only JSON."


def build_critic_response_format(allowed_evidence_refs: tuple[str, ...]) -> dict[str, Any]:
    return {
    "type": "object", "additionalProperties": False,
    "required": ["overall_assessment", "failure_modes", "uncertainties", "insufficient_evidence"],
    "properties": {
        "overall_assessment": {"type": "string"},
        "failure_modes": {
            "type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["category", "severity", "confidence", "evidence_refs", "diagnosis", "verifier_weakness", "refinement_goal"],
                "properties": {
                    "category": {"type": "string", "enum": ["OVER_PERMISSIVE_ACCEPTANCE", "OVER_RESTRICTIVE_REJECTION", "RISK_CALIBRATION_ERROR", "CONTEXT_FEATURE_UNDERUSE", "TEMPORAL_REASONING_GAP", "COLLECTIVE_RISK_UNDERESTIMATION", "REASON_CONTRACT_FAILURE", "VERIFIER_EXECUTION_FAILURE", "INSUFFICIENT_EVIDENCE", "OTHER"]},
                    "severity": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                    "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                    "evidence_refs": {"type": "array", "uniqueItems": True, "items": {"type": "string", "enum": list(allowed_evidence_refs)}},
                    "diagnosis": {"type": "string"}, "verifier_weakness": {"type": "string"},
                    "refinement_goal": {"type": "string"},
                },
            },
        },
        "uncertainties": {"type": "array", "items": {"type": "string"}},
        "insufficient_evidence": {"type": "boolean"},
    },
    }


# Compatibility name for schema-shape inspection; production calls always build a bundle-specific schema.
CRITIC_RESPONSE_FORMAT = build_critic_response_format(tuple(f"E{i}" for i in range(1, 6)))
