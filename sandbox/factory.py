from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from omegaconf import OmegaConf

from GO.critic import stable_verifier_source_id
from GO.refiner import validate_generated_verifier

from .generated_verifier import SandboxedGeneratedVerifier


class GeneratedVerifierNotApprovedError(ValueError): pass


@dataclass(frozen=True, slots=True)
class SandboxedGeneratedVerifierFactory:
    source_path: Path
    expected_verifier_id: str
    sandbox_config_path: Path
    validation_artifact: Path
    parent_verifier_id: str | None = None
    verifier_type: str = "sandboxed_generated"

    @property
    def verifier_id(self): return self.expected_verifier_id

    def _preflight(self):
        if not self.source_path.is_file() or not self.validation_artifact.is_file():
            raise GeneratedVerifierNotApprovedError("source or sandbox approval artifact is missing")
        source_bytes = self.source_path.read_bytes()
        try: source = source_bytes.decode("utf-8")
        except UnicodeDecodeError as exc: raise GeneratedVerifierNotApprovedError("source is not UTF-8") from exc
        if stable_verifier_source_id(source) != self.expected_verifier_id:
            raise GeneratedVerifierNotApprovedError("source ID does not match expected verifier ID")
        validation = validate_generated_verifier(source)
        if not validation.passed:
            raise GeneratedVerifierNotApprovedError("source failed execution-time static validation")
        approval = json.loads(self.validation_artifact.read_text(encoding="utf-8"))
        if approval.get("status") != "PASS" or not approval.get("sandbox_validated") or approval.get("verifier_id") != self.expected_verifier_id:
            raise GeneratedVerifierNotApprovedError("sandbox approval does not authorize this verifier")
        approved_config_path = self.validation_artifact.with_name("sandbox_config.json")
        if not approved_config_path.is_file():
            raise GeneratedVerifierNotApprovedError("approved sandbox config snapshot is missing")
        approved_config = json.loads(approved_config_path.read_text(encoding="utf-8"))
        current_config = dict(OmegaConf.to_container(OmegaConf.load(self.sandbox_config_path).sandbox, resolve=True))
        if current_config != approved_config:
            raise GeneratedVerifierNotApprovedError("runtime sandbox config differs from approved config")
        return source, hashlib.sha256(source_bytes).hexdigest(), validation, approval

    def create(self):
        source, source_hash, _, _ = self._preflight()
        verifier = SandboxedGeneratedVerifier(source, self.expected_verifier_id, config_path=self.sandbox_config_path)
        verifier.source_sha256 = source_hash
        verifier.sandbox_validation_artifact = str(self.validation_artifact)
        verifier.parent_verifier_id = self.parent_verifier_id
        return verifier.start()

    def configure(self, cfg):
        cfg.experiment.condition = "generated_verifier_integration_smoke"
        cfg.fishery.env.inject_universalization = False
        cfg.verifier.enabled = True
        cfg.verifier.type = self.verifier_type
        cfg.verifier.max_retries = 3
