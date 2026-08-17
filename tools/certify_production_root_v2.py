from __future__ import annotations
import hashlib,json,os,shutil,sys,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()
from GO.critic.evidence_schemas import canonical_json
from GO.protocols.production_admission_v2 import certify_root_v2
from GO.protocols.production_training_v2 import projected_initial_state

SOURCE=ROOT/"GO/verifiers/root/verifier.py";PROTOCOL=ROOT/"GO/protocols/fishery_synthesis_train_v2.json";FREEZE=ROOT/"GO/protocols/fishery_synthesis_train_v2_freeze.json";CERT=ROOT/"GO/protocols/fishery_synthesis_train_v2_root_carry_forward.json";CONFIG=ROOT/"GO/configs/sandbox.yaml"
OUTPUT=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"
class ProductionAdmissionIntegrityError(RuntimeError):pass
def sha_file(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value,jsonl=False):
 path.parent.mkdir(parents=True,exist_ok=True);text="".join(canonical_json(x)+"\n" for x in value) if jsonl else canonical_json(value);path.write_text(text,encoding="utf-8")
def verify_existing(root:Path):
 manifest=json.loads((root/"artifact_manifest.json").read_text(encoding="utf-8"))
 for rel,digest in manifest["files"].items():
  if not (root/rel).is_file() or sha_file(root/rel)!=digest:raise ProductionAdmissionIntegrityError(f"immutable V2 admission conflict: {rel}")
 admission=json.loads((root/"production_admission.json").read_text(encoding="utf-8"))
 if admission["certification_status"]!="APPROVED":raise ProductionAdmissionIntegrityError("existing admission is not approved")
 return admission
def main():
 if OUTPUT.exists():
  admission=verify_existing(OUTPUT);print(canonical_json({"admission_id":admission["admission_id"],"status":"APPROVED","reused":True,"worker_starts":0,"path":str(OUTPUT)}));return
 admission,data=certify_root_v2(ROOT,SOURCE,PROTOCOL,FREEZE,CERT,CONFIG);ad={k:getattr(admission,k) for k in admission.__slots__}
 readiness={"schema_version":"v2-root-admission-readiness-v1","protocol_version":admission.protocol_version,"tree_id":admission.production_tree_id,"root_verifier_id":admission.verifier_id,"v2_admission_id":admission.admission_id,"carry_forward_certificate_id":data["certificate"]["certificate_id"],"status":"V2_READY_FOR_TREE_BOOTSTRAP","tree_initialized":False,"projected_bootstrap":projected_initial_state(ROOT)}
 tmp=OUTPUT.parent/(".tmp-"+uuid.uuid4().hex[:16]);tmp.mkdir(parents=True)
 values={"source_manifest.json":{"verifier_id":admission.verifier_id,"source_sha256":admission.source_sha256,"canonical_source_path":admission.source_path},"static_validation.json":data["static"],"sandbox/config_snapshot.json":{"profile":"admission","sandbox_config_hash":admission.sandbox_config_hash},"sandbox/determinism.json":data["stable_sandbox"],"sandbox/filesystem_check.json":{"unexpected_files":data["sandbox"]["unexpected_files"],"passed":not data["sandbox"]["unexpected_files"]},"sandbox/summary.json":data["sandbox"],"production_admission.json":ad,"V2_ROOT_ADMISSION_READY.json":readiness}
 for rel,value in values.items():write(tmp/rel,value)
 write(tmp/"sandbox/synthetic_contexts.jsonl",data["contexts"],True);write(tmp/"sandbox/decisions.jsonl",data["sandbox"]["results"],True)
 files={str(p.relative_to(tmp)).replace("\\","/"):sha_file(p) for p in sorted(tmp.rglob("*")) if p.is_file()};write(tmp/"artifact_manifest.json",{"schema_version":"production-admission-artifact-manifest-v1","admission_id":admission.admission_id,"files":files})
 try:os.replace(tmp,OUTPUT)
 except FileExistsError:
  shutil.rmtree(tmp);existing=verify_existing(OUTPUT)
  if existing["admission_id"]!=admission.admission_id:raise ProductionAdmissionIntegrityError("same namespace has conflicting admission")
 print(canonical_json({"admission_id":admission.admission_id,"status":admission.certification_status,"reused":False,"worker_starts":data["sandbox"]["worker_starts"],"verify_calls":len(data["sandbox"]["results"]),"path":str(OUTPUT)}))
if __name__=="__main__":main()
