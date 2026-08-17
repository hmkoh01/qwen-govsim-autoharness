from __future__ import annotations
import json,os,sys
from pathlib import Path
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward
from GO.protocols.production_training_v3 import *
class ProtocolV3FreezeIntegrityError(RuntimeError):pass
def once(path,value):
 data=canonical_json(value)
 if path.exists():
  if path.read_text(encoding="utf-8")!=data:raise ProtocolV3FreezeIntegrityError("conflicting "+path.name)
  return
 q=path.with_suffix(path.suffix+".tmp");q.write_text(data,encoding="utf-8");os.replace(q,path)
def freeze(workspace:Path):
 w=Path(workspace).resolve();v2=w/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf/finalization";marker=json.loads((v2/"PRODUCTION_SYNTHESIS_FROZEN.json").read_text(encoding="utf-8"));manifest=json.loads((v2/"artifact_manifest.json").read_text(encoding="utf-8"))
 if marker["finalization_id"]!=PREDECESSOR["predecessor_finalization_id"] or manifest["v2_production_synthesis_final_manifest_hash"]!=PREDECESSOR["predecessor_manifest_hash"] or marker["allow_resume"]:raise ProtocolV3FreezeIntegrityError("V2 predecessor freeze mismatch")
 provenance=production_provenance_manifest(w);certificate=carry_forward_certificate(w);validate_actual_root_carry_forward(w,certificate);tree=production_tree_id(w)
 if tree in ("sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96",PREDECESSOR["predecessor_tree_id"]):raise ProtocolV3FreezeIntegrityError("V3 tree collision")
 if any(x in canonical_json(provenance).lower() for x in ("tbd","unknown","placeholder","pending-hash")):raise ProtocolV3FreezeIntegrityError("placeholder")
 out=w/"GO/protocols";eq=evaluation_equivalence_manifest(w);doc={"schema_version":"production-protocol-freeze-v1","protocol_version":PROTOCOL_VERSION,"status":"FROZEN_BEFORE_EXECUTION","production_provenance_hash":production_provenance_hash(w),"precomputed_tree_id":tree,"evaluation_equivalence_hash":evaluation_equivalence_hash(w),"carry_forward_certificate_id":certificate["certificate_id"],"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"diagnosis_renderer_version":RENDERER_VERSION,"budget":BUDGET,"predecessor":PREDECESSOR,"tree_initialized":False,"root_admission_executed":False,"execution_blocker":"V3_ROOT_PRODUCTION_ADMISSION_REQUIRED"}
 once(out/"fishery_synthesis_train_v3.json",provenance);once(out/"fishery_synthesis_train_v3_evaluation_equivalence.json",eq|{"evaluation_equivalence_hash":evaluation_equivalence_hash(w)});once(out/"fishery_synthesis_train_v3_root_carry_forward.json",certificate);once(out/"fishery_synthesis_train_v3_freeze.json",doc);return doc
if __name__=="__main__":print(canonical_json(freeze(W)))
