from __future__ import annotations
import json,os
from dataclasses import dataclass
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.mutation.operator_v2 import MutationPipelineV2,_mid
from GO.protocols.failure_selection import FailureSelector
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter
from GO.protocols.production_training_v2 import *

class LiveMutationDependencyError(RuntimeError):pass
class DuplicateSelectorInvocationError(RuntimeError):pass
class SimulatedPostSelectionCrash(RuntimeError):pass
@dataclass(frozen=True)
class LiveMutationDependencies:status:str;mutation_id_builder:object;storage:object;failure_selector:object
def prepare_live_mutation_dependencies(workspace:Path,*,symbol_probe=None,storage_factory=None,writer_probe=None):
 try:
  w=Path(workspace);provenance=json.loads((w/"GO/protocols/fishery_synthesis_train_v2.json").read_text(encoding="utf-8"));freeze=json.loads((w/"GO/protocols/fishery_synthesis_train_v2_freeze.json").read_text(encoding="utf-8"))
  if provenance!=production_provenance_manifest(w) or freeze.get("status")!="FROZEN_BEFORE_EXECUTION":raise ValueError("frozen protocol mismatch")
  required=(CRITIC_PROMPT_VERSION,CRITIC_SCHEMA_VERSION,REFINER_PROMPT_VERSION,OUTPUT_SCHEMA_VERSION,MUTATION_CONFIG_HASH)
  if symbol_probe:symbol_probe(required)
  test_id=_mid(ROOT_VERIFIER_ID,ROOT_EVALUATION_ID,1000,"0"*64)
  pipeline=MutationPipelineV2.production() if storage_factory is None else storage_factory()
  pipeline.artifact_storage.preflight(test_id)
  if writer_probe:writer_probe()
  for value in (ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter,ProductionMutationInputAdapter,FailureSelector):
   if not callable(value):raise TypeError("dependency is not callable")
  return LiveMutationDependencies("READY",_mid,pipeline.artifact_storage,FailureSelector())
 except Exception as exc:raise LiveMutationDependencyError(f"live mutation dependency preflight failed: {type(exc).__name__}: {exc}") from exc
def _durable(path:Path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp")
 with tmp.open("w",encoding="utf-8") as f:f.write(canonical_json(value));f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)
class DurableSelectionTransaction:
 def __init__(self,root:Path):self.root=Path(root);self._invoked=False
 def pending(self):
  p=self.root/"pending_selection.json";return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
 def select_and_commit(self,selector,tree,*,crash_after_durable=False):
  if self._invoked:raise DuplicateSelectorInvocationError("same-process selector invocation already occurred")
  if self.pending() is not None:raise DuplicateSelectorInvocationError("durable PENDING_MUTATION selection must be resumed")
  self._invoked=True;decision=selector.select(tree);record={**decision.to_dict(),"status":"PENDING_MUTATION"}
  _durable(self.root/"pending_selection.json",record);_durable(self.root/"selector_state.json",selector.checkpoint())
  if crash_after_durable:raise SimulatedPostSelectionCrash("selection and RNG are durable")
  return record
 def resume_pending(self):
  value=self.pending()
  if value is None:raise DuplicateSelectorInvocationError("no persisted selection to resume")
  return value
 def complete_pending(self,completion:dict):
  pending=self.root/"pending_selection.json"
  if not pending.exists():raise DuplicateSelectorInvocationError("no persisted selection to complete")
  committed=self.root/"committed_selection.json"
  if committed.exists():raise DuplicateSelectorInvocationError("selection already completed")
  os.replace(pending,committed);_durable(self.root/"selection_completion.json",completion)
