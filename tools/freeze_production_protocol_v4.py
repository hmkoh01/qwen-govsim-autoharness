from __future__ import annotations
import json,os,sys
from pathlib import Path
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward
from GO.protocols.production_training_v4 import *
class ProtocolV4FreezeIntegrityError(RuntimeError):pass
def once(path,value):
 data=canonical_json(value)
 if path.exists():
  if path.read_text(encoding="utf-8")!=data:raise ProtocolV4FreezeIntegrityError("conflicting "+path.name)
  return
 q=path.with_suffix(path.suffix+".tmp");q.write_text(data,encoding="utf-8");os.replace(q,path)
def freeze(workspace:Path):
 w=Path(workspace).resolve();v3=w/"GO/outputs/production_search/6a34db7010801344eee3d9c15de2d06a85285ea1cdd9a6970af0fa3ac7fe831c/finalization";marker=json.loads((v3/"PRODUCTION_SYNTHESIS_FROZEN.json").read_text(encoding="utf-8"));manifest=json.loads((v3/"artifact_manifest.json").read_text(encoding="utf-8"))
 if marker["finalization_id"]!=PREDECESSOR["predecessor_finalization_id"] or manifest["v3_production_synthesis_final_manifest_hash"]!=PREDECESSOR["predecessor_manifest_hash"] or marker["allow_resume"]:raise ProtocolV4FreezeIntegrityError("V3 predecessor freeze mismatch")
 provenance=production_provenance_manifest(w);certificate=carry_forward_certificate(w);validate_actual_root_carry_forward(w,certificate);tree=production_tree_id(w)
 if tree in {"sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","sha256:28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf",PREDECESSOR["predecessor_tree_id"]}:raise ProtocolV4FreezeIntegrityError("V4 tree collision")
 if any(x in canonical_json(provenance).lower() for x in ("tbd","todo","unknown","pending","placeholder","later")):raise ProtocolV4FreezeIntegrityError("placeholder")
 out=w/"GO/protocols";eq=evaluation_equivalence_manifest(w);doc={"schema_version":"production-protocol-freeze-v1","protocol_version":PROTOCOL_VERSION,"status":"FROZEN_BEFORE_EXECUTION","production_provenance_hash":production_provenance_hash(w),"precomputed_tree_id":tree,"evaluation_equivalence_hash":evaluation_equivalence_hash(w),"carry_forward_certificate_id":certificate["certificate_id"],"critic_prompt_version":CRITIC_PROMPT_VERSION,"critic_schema_version":CRITIC_SCHEMA_VERSION,"diagnosis_renderer_version":RENDERER_VERSION,"refiner_prompt_version":REFINER_PROMPT_VERSION,"refiner_schema_version":OUTPUT_SCHEMA_VERSION,"source_assembler_version":ASSEMBLER_VERSION,"budget":BUDGET,"predecessor":PREDECESSOR,"tree_initialized":False,"root_admission_executed":False,"execution_blocker":"V4_ROOT_PRODUCTION_ADMISSION_REQUIRED"}
 once(out/"fishery_synthesis_train_v4.json",provenance);once(out/"fishery_synthesis_train_v4_evaluation_equivalence.json",eq|{"evaluation_equivalence_hash":evaluation_equivalence_hash(w)});once(out/"fishery_synthesis_train_v4_root_carry_forward.json",certificate);once(out/"fishery_synthesis_train_v4_scientific_isolation.json",scientific_isolation_manifest());once(out/"fishery_synthesis_train_v4_freeze.json",doc);return doc
if __name__=="__main__":print(canonical_json(freeze(W)))
