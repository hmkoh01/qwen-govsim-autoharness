from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from GO.critic.prompt_v5 import CRITIC_V5_SCHEMA, FAILURE_MECHANISMS, SAFETY_PROPERTIES, parse_critic_v5
from GO.mutation.critic_v5_refiner_v6_renderer import RENDERER_VERSION, render_v5_diagnosis
from GO.mutation.operator_v3 import MutationPipelineV3, _mid
from GO.protocols.failure_selection import FailureSelector
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter, ProductionEvaluationAdapter, ProductionMutationInputAdapter
from GO.protocols.production_training_v3 import (
    CRITIC_PROMPT_VERSION, CRITIC_SCHEMA_VERSION, MUTATION_CONFIG_HASH, OUTPUT_SCHEMA_VERSION,
    PROTOCOL_VERSION, REFINER_PROMPT_VERSION, production_provenance_manifest,
)
from GO.refiner.prompt_v6 import build_refiner_v6_prompt


class LiveMutationV3DependencyError(RuntimeError):
    pass


@dataclass(frozen=True)
class LiveMutationV3Dependencies:
    status: str
    mutation_id_builder: object
    pipeline: object
    failure_selector: object


def prepare_live_mutation_dependencies_v3(workspace: Path, *, symbol_probe=None, writer_probe=None):
    try:
        w = Path(workspace)
        provenance = json.loads((w / "GO/protocols/fishery_synthesis_train_v3.json").read_text(encoding="utf-8"))
        freeze = json.loads((w / "GO/protocols/fishery_synthesis_train_v3_freeze.json").read_text(encoding="utf-8"))
        if provenance != production_provenance_manifest(w) or freeze.get("status") != "FROZEN_BEFORE_EXECUTION":
            raise ValueError("frozen protocol mismatch")
        required = (CRITIC_PROMPT_VERSION, CRITIC_SCHEMA_VERSION, tuple(FAILURE_MECHANISMS), tuple(SAFETY_PROPERTIES), RENDERER_VERSION, REFINER_PROMPT_VERSION, OUTPUT_SCHEMA_VERSION, MUTATION_CONFIG_HASH)
        if symbol_probe:
            symbol_probe(required)
        fixture = parse_critic_v5('{"desired_safety_properties":["PRESERVE_VALID_LOW_RISK_CANDIDATES"],"evidence_refs":["E1"],"failure_mechanisms":[{"evidence_refs":["E1"],"mechanism":"AGGRESSIVE_EXTRACTION"}]}', ("E1",))
        rendered = render_v5_diagnosis(fixture)
        if rendered != render_v5_diagnosis(fixture) or "BEGIN VALIDATED QUALITATIVE DIAGNOSIS" not in build_refiner_v6_prompt("def verify(context):\n return {}", fixture.to_dict(), "{}"):
            raise ValueError("renderer/refiner readiness mismatch")
        pipeline = MutationPipelineV3.production()
        pipeline.artifact_storage.preflight(_mid("sha256:" + "0" * 64, "sha256:" + "1" * 64, 1000, "2" * 64))
        if writer_probe:
            writer_probe()
        for value in (ProtocolBoundVerifierArtifactAdapter, ProductionEvaluationAdapter, ProductionMutationInputAdapter, FailureSelector, CRITIC_V5_SCHEMA):
            if value is None:
                raise TypeError("dependency unavailable")
        return LiveMutationV3Dependencies("READY", _mid, pipeline, FailureSelector())
    except Exception as exc:
        raise LiveMutationV3DependencyError(f"V3 live mutation dependency preflight failed: {type(exc).__name__}: {exc}") from exc
