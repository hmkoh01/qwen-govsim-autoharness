from __future__ import annotations
import json,os,sys
from pathlib import Path

if __package__ in (None,""):
 workspace_root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(workspace_root));sys.path.insert(0,str(workspace_root/"govsim"))
 from GO.adapters.pathfinder_compat import install as install_pathfinder
 from GO.logging.wandb_compat import install as install_wandb
 install_pathfinder();install_wandb()
from GO.critic.evidence_schemas import canonical_json
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward
from GO.protocols.production_training_v2 import *

class ProtocolV2FreezeIntegrityError(RuntimeError):pass
def _write_once(path:Path,value:dict):
 data=canonical_json(value)
 if path.exists():
  if path.read_text(encoding="utf-8")!=data:raise ProtocolV2FreezeIntegrityError(f"conflicting frozen artifact: {path.name}")
  return
 tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(data,encoding="utf-8");os.replace(tmp,path)
def freeze(workspace:Path)->dict:
 w=Path(workspace).resolve();v1=w/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96/finalization"
 marker=json.loads((v1/"PRODUCTION_SYNTHESIS_FROZEN.json").read_text(encoding="utf-8"));manifest=json.loads((v1/"artifact_manifest.json").read_text(encoding="utf-8"))
 if marker["finalization_id"]!=PREDECESSOR["predecessor_finalization_id"] or manifest["production_synthesis_final_manifest_hash"]!=PREDECESSOR["predecessor_manifest_hash"] or marker["allow_resume"]:raise ProtocolV2FreezeIntegrityError("V1 predecessor is not the expected immutable freeze")
 provenance=production_provenance_manifest(w);tree_id=production_tree_id(w);certificate=carry_forward_certificate(w)
 validate_actual_root_carry_forward(w,certificate)
 if tree_id==PREDECESSOR["predecessor_tree_id"]:raise ProtocolV2FreezeIntegrityError("V2 tree must be distinct")
 if any(x in canonical_json(provenance).lower() for x in ("tbd","unknown","placeholder")):raise ProtocolV2FreezeIntegrityError("unresolved provenance placeholder")
 out=w/"GO/protocols";out.mkdir(parents=True,exist_ok=True)
 equivalence=evaluation_equivalence_manifest(w)
 freeze_doc={"schema_version":"production-protocol-freeze-v1","protocol_version":PROTOCOL_VERSION,"status":"FROZEN_BEFORE_EXECUTION","production_provenance_hash":production_provenance_hash(w),"precomputed_tree_id":tree_id,"evaluation_equivalence_hash":evaluation_equivalence_hash(w),"root_carry_forward_eligible":True,"carry_forward_certificate_id":certificate["certificate_id"],"critic_prompt_version":CRITIC_PROMPT_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"budget":BUDGET,"predecessor":PREDECESSOR,"tree_initialized":False,"root_admission_executed":False,"execution_blocker":"V2_ROOT_PRODUCTION_ADMISSION_REQUIRED"}
 _write_once(out/"fishery_synthesis_train_v2.json",provenance)
 _write_once(out/"fishery_synthesis_train_v2_evaluation_equivalence.json",equivalence|{"evaluation_equivalence_hash":evaluation_equivalence_hash(w)})
 _write_once(out/"fishery_synthesis_train_v2_root_carry_forward.json",certificate)
 _write_once(out/"fishery_synthesis_train_v2_freeze.json",freeze_doc)
 return freeze_doc
if __name__=="__main__":print(canonical_json(freeze(Path(__file__).resolve().parents[2])))
