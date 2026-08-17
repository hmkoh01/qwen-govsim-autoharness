from __future__ import annotations
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()
from GO.protocols.production_admission import certify_root,hash_json
from GO.protocols.production_training import canonical_json

SOURCE=ROOT/"GO/verifiers/root/verifier.py"
PROTOCOL=ROOT/"GO/protocols/fishery_synthesis_train_v1.json"
CONFIG=ROOT/"GO/configs/sandbox.yaml"
OUTPUT=ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(canonical_json(value),encoding="utf-8")
def jsonl(path,values):path.parent.mkdir(parents=True,exist_ok=True);path.write_text("".join(canonical_json(x)+"\n" for x in values),encoding="utf-8")
def main():
 existing=OUTPUT/"production_admission.json"
 if existing.exists():
  value=json.loads(existing.read_text(encoding="utf-8"))
  from GO.critic import stable_verifier_source_id
  from GO.protocols.production_training import PRODUCTION_PROVENANCE_HASH,PROTOCOL_VERSION,SANDBOX_CONFIG_HASH
  if value.get("verifier_id")!=stable_verifier_source_id(SOURCE.read_text(encoding="utf-8")) or value.get("production_provenance_hash")!=PRODUCTION_PROVENANCE_HASH or value.get("protocol_version")!=PROTOCOL_VERSION or value.get("sandbox_config_hash")!=SANDBOX_CONFIG_HASH or value.get("certification_status")!="APPROVED":raise RuntimeError("existing admission no longer matches immutable inputs")
  print(json.dumps({"admission_id":value["admission_id"],"status":"APPROVED","reused":True,"path":str(OUTPUT)},indent=2));return
 admission,data=certify_root(SOURCE,PROTOCOL,CONFIG)
 files={OUTPUT/"source_manifest.json":{"verifier_id":admission.verifier_id,"source_sha256":admission.source_sha256,"canonical_source_path":admission.source_path},
        OUTPUT/"static_validation.json":data["static"],OUTPUT/"sandbox/config_snapshot.json":{"sandbox_config_hash":admission.sandbox_config_hash},
        OUTPUT/"sandbox/determinism.json":data["stable_sandbox"],OUTPUT/"sandbox/filesystem_check.json":{"unexpected_files":data["sandbox"]["unexpected_files"],"passed":not data["sandbox"]["unexpected_files"]},
        OUTPUT/"sandbox/summary.json":data["sandbox"],OUTPUT/"production_admission.json":admission.__dict__ if hasattr(admission,"__dict__") else {k:getattr(admission,k) for k in admission.__slots__}}
 for path,value in files.items():
  content=canonical_json(value)
  if path.exists() and path.read_text(encoding="utf-8")!=content:raise RuntimeError(f"immutable artifact conflict: {path}")
  if not path.exists():write(path,value)
 jsonl(OUTPUT/"sandbox/synthetic_contexts.jsonl",data["contexts"])
 jsonl(OUTPUT/"sandbox/decisions.jsonl",data["sandbox"]["results"])
 print(json.dumps({"admission_id":admission.admission_id,"status":admission.certification_status,"path":str(OUTPUT)},indent=2))
if __name__=="__main__":main()
