from __future__ import annotations

import hashlib
import json
import platform
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

import requests
from omegaconf import OmegaConf

from GO.critic import stable_verifier_source_id
from GO.critic.evidence_schemas import canonical_json
from GO.runners.run_fishery import WORKSPACE

from .prompt import REFINER_PROMPT_VERSION, SYSTEM_PROMPT, build_refiner_prompt, refiner_prompt_hash
from .schemas import GeneratedVerifierCandidate, RefinerInput, candidate_provenance_id
from .static_validator import StaticValidationError, StaticValidationErrorCode, StaticValidationResult, validate_generated_verifier
from .structured_output import REFINER_GENERATION_SCHEMA, RefinerEnvelopeError, parse_refiner_generation_envelope


class RefinerInputIntegrityError(ValueError):
    pass


class RefinementSkippedInsufficientEvidence(ValueError):
    pass


class RefinerClient(Protocol):
    def complete(self, *, system_prompt: str, user_prompt: str, config: dict[str, Any]) -> dict[str, Any]: ...


class OllamaRefinerClient:
    def complete(self, *, system_prompt: str, user_prompt: str, config: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "model": config["model"],
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "stream": False, "think": bool(config["think"]),
            "options": {
                "temperature": float(config["temperature"]), "seed": int(config["seed"]),
                "num_predict": int(config["num_predict"]),
            },
            "format": REFINER_GENERATION_SCHEMA,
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


def _hash_json(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def validate_refiner_input(value: RefinerInput) -> str:
    diagnosis, view = value.critic_diagnosis, value.prompt_view
    if view.split != "train":
        raise RefinerInputIntegrityError("Refiner accepts train evidence only")
    if diagnosis.input_bundle_hash != view.input_bundle_hash:
        raise RefinerInputIntegrityError("diagnosis and PromptView bundle hashes differ")
    parent_id = stable_verifier_source_id(value.current_source)
    if diagnosis.verifier_id != parent_id or view.verifier_id != parent_id:
        raise RefinerInputIntegrityError("parent source, diagnosis, and PromptView verifier IDs differ")
    if diagnosis.insufficient_evidence and not diagnosis.failure_modes:
        raise RefinementSkippedInsufficientEvidence("validated Critic diagnosis has insufficient evidence")
    return parent_id


class QwenRefinerRunner:
    def __init__(self, *, config_path: Path | None = None, output_root: Path | None = None, client: RefinerClient | None = None):
        cfg = OmegaConf.load(config_path or WORKSPACE / "GO" / "configs" / "refiner.yaml")
        self.config = dict(OmegaConf.to_container(cfg.refiner, resolve=True))
        self.config_hash = _hash_json(self.config)
        self.output_root = output_root or WORKSPACE / "GO" / "outputs" / "refiners"
        self.client = client or OllamaRefinerClient()
        manifest = json.loads((WORKSPACE / "GO" / "baselines" / "manifest.json").read_text(encoding="utf-8"))
        self.model_digest = str(manifest["model"]["ollama_id"])
        self.dependency_hash = str(manifest["environment"]["pip_freeze_sha256"])

    def refine(self, value: RefinerInput, *, refiner_run_id: str | None = None):
        parent_id = validate_refiner_input(value)
        user_prompt = build_refiner_prompt(value, str(self.config["prompt_version"]))
        prompt_hash = refiner_prompt_hash(SYSTEM_PROMPT, user_prompt)
        refiner_run_id = refiner_run_id or f"refiner_{prompt_hash[:12]}"
        root = self.output_root / refiner_run_id
        root.mkdir(parents=True, exist_ok=False)
        (root / "current_verifier.py").write_text(value.current_source, encoding="utf-8")
        (root / "critic_diagnosis.json").write_text(value.critic_diagnosis.canonical_json(), encoding="utf-8")
        (root / "prompt_view.json").write_text(value.prompt_view.to_json(), encoding="utf-8")
        (root / "prompt.txt").write_text(f"SYSTEM:\n{SYSTEM_PROMPT}\n\nUSER:\n{user_prompt}", encoding="utf-8")
        metadata = {
            "status": "started", "model": self.config["model"], "model_digest": self.model_digest,
            "think": self.config["think"], "temperature": self.config["temperature"],
            "seed": self.config["seed"], "num_predict": self.config["num_predict"],
            "timeout_seconds": self.config["timeout_seconds"], "prompt_version": self.config["prompt_version"],
            "prompt_hash": prompt_hash, "refiner_config_hash": self.config_hash,
            "parent_verifier_id": parent_id, "input_bundle_hash": value.prompt_view.input_bundle_hash,
            "critic_diagnosis_id": value.critic_diagnosis.stable_id(),
            "python_version": platform.python_version(), "dependency_hash": self.dependency_hash,
            "generated_source_execution_count": 0,
            "thinking_field_role": "generation-time reasoning trace; excluded from source extraction",
        }
        candidate = None
        try:
            raw = self.client.complete(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt, config=self.config)
            (root / "raw_response.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            message = raw.get("message") or {}
            content = str(message.get("content") or "")
            envelope = None
            envelope_status = "not_parsed"
            try:
                envelope = parse_refiner_generation_envelope(content)
                envelope_status = "valid"
                source = envelope.source
                validation = validate_generated_verifier(source)
                verifier_id = stable_verifier_source_id(source)
            except RefinerEnvelopeError as exc:
                envelope_status = "invalid"
                source, verifier_id = "", None
                validation = StaticValidationResult(False, (
                    StaticValidationError(exc.code, str(exc)),
                ), 0, 0, 0, (), ())
            if envelope is not None:
                (root / "generation_envelope.json").write_text(
                    json.dumps(envelope.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
                )
            (root / "candidate_verifier.py").write_bytes(source.encode("utf-8"))
            source_sha256 = hashlib.sha256(source.encode("utf-8")).hexdigest()
            (root / "static_validation.json").write_text(json.dumps(validation.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            diagnosis_id = value.critic_diagnosis.stable_id()
            candidate_id = candidate_provenance_id(parent_id, diagnosis_id, verifier_id or "invalid", self.config_hash)
            generation = {
                "prompt_tokens": raw.get("prompt_eval_count"), "completion_tokens": raw.get("eval_count"),
                "done_reason": raw.get("done_reason"), "latency_ms": raw.get("client_latency_ms"),
                "thinking_present": bool(message.get("thinking")), "final_content_present": bool(content.strip()),
                "json_status": envelope_status, "source_sha256": source_sha256,
                "candidate_file_sha256": hashlib.sha256((root / "candidate_verifier.py").read_bytes()).hexdigest(),
            }
            candidate = GeneratedVerifierCandidate(
                candidate_id, parent_id, value.prompt_view.input_bundle_hash, diagnosis_id,
                source, verifier_id, validation.passed,
                tuple(asdict(error) for error in validation.errors), str(self.config["model"]),
                self.model_digest, self.config_hash, str(self.config["prompt_version"]), prompt_hash, generation,
            )
            (root / "candidate.json").write_text(json.dumps(candidate.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            metadata.update({"status": "success" if validation.passed else "static_validation_failed", "candidate_id": candidate_id, "verifier_id": verifier_id, **generation})
            return candidate, root, metadata
        finally:
            (root / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
