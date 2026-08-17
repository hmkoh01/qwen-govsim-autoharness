from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from GO.critic.prompt_v5 import CRITIC_V5_SCHEMA,FAILURE_MECHANISMS,SAFETY_PROPERTIES,parse_critic_v5
from GO.mutation.critic_v5_refiner_v7_renderer import RENDERER_VERSION,render_v5_diagnosis
from GO.mutation.operator_v4 import MutationPipelineV4,_mid
from GO.mutation.refiner_v7_source_assembler import ASSEMBLER_VERSION,assemble_source_lines
from GO.protocols.failure_selection import FailureSelector
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v4 import *
from GO.refiner.prompt_v7 import REFINER_V7_SCHEMA,RefinerV7Envelope,build_refiner_v7_prompt,parse_refiner_v7_envelope

class LiveMutationV4DependencyError(RuntimeError):pass
@dataclass(frozen=True)
class LiveMutationV4Dependencies:
 status:str;mutation_id_builder:object;pipeline:object;failure_selector:object

def prepare_live_mutation_dependencies_v4(workspace:Path,*,symbol_probe=None,writer_probe=None):
 try:
  w=Path(workspace);provenance=json.loads((w/"GO/protocols/fishery_synthesis_train_v4.json").read_text(encoding="utf-8"));freeze=json.loads((w/"GO/protocols/fishery_synthesis_train_v4_freeze.json").read_text(encoding="utf-8"))
  if provenance!=production_provenance_manifest(w) or freeze.get("status")!="FROZEN_BEFORE_EXECUTION":raise ValueError("frozen protocol mismatch")
  required=(CRITIC_PROMPT_VERSION,CRITIC_SCHEMA_VERSION,tuple(FAILURE_MECHANISMS),tuple(SAFETY_PROPERTIES),RENDERER_VERSION,REFINER_PROMPT_VERSION,OUTPUT_SCHEMA_VERSION,ASSEMBLER_VERSION,MUTATION_CONFIG_HASH)
  if symbol_probe:symbol_probe(required)
  fixture=parse_critic_v5('{"desired_safety_properties":["PRESERVE_VALID_LOW_RISK_CANDIDATES"],"evidence_refs":["E1"],"failure_mechanisms":[{"evidence_refs":["E1"],"mechanism":"AGGRESSIVE_EXTRACTION"}]}',("E1",))
  if render_v5_diagnosis(fixture)!=render_v5_diagnosis(fixture):raise ValueError("renderer nondeterministic")
  envelope=parse_refiner_v7_envelope('{"source_lines":["def verify(context):","    return {\\"accept\\": True, \\"risk_score\\": 0.0, \\"reason\\": \\"ok\\"}"]}')
  if assemble_source_lines(envelope).source!='def verify(context):\n    return {"accept": True, "risk_score": 0.0, "reason": "ok"}\n':raise ValueError("assembler mismatch")
  for bad in ('{"source":"def verify(context): pass"}','{"source_lines":["def wrong(context):","    pass"]}','{"source_lines":["def verify(context):"]}'):
   try:parse_refiner_v7_envelope(bad);raise ValueError("V7 negative fixture accepted")
   except ValueError as exc:
    if str(exc)=="V7 negative fixture accepted":raise
  if "BEGIN VALIDATED QUALITATIVE DIAGNOSIS" not in build_refiner_v7_prompt("def verify(context):\n return {}",fixture.to_dict(),"{}"):raise ValueError("V7 prompt mismatch")
  pipeline=MutationPipelineV4.production();pipeline.artifact_storage.preflight(_mid("sha256:"+"0"*64,"sha256:"+"1"*64,1000,"2"*64))
  if writer_probe:writer_probe()
  for value in (ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter,FailureSelector,CRITIC_V5_SCHEMA,REFINER_V7_SCHEMA):
   if value is None:raise TypeError("dependency unavailable")
  return LiveMutationV4Dependencies("READY",_mid,pipeline,FailureSelector())
 except Exception as exc:raise LiveMutationV4DependencyError(f"V4 live mutation dependency preflight failed: {type(exc).__name__}: {exc}") from exc
