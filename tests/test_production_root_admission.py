from __future__ import annotations
import json
from pathlib import Path
import pytest
from GO.protocols import *

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"verifiers/root/verifier.py"
ADMISSION_ROOT=ROOT/"outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"
APPROVAL=ADMISSION_ROOT/"production_admission.json"
def node(path=SOURCE,verifier_id=ROOT_VERIFIER_ID):return type("Node",(),{"source_artifact_ref":str(path),"verifier_id":verifier_id})()
def mutate_approval(tmp_path,**changes):
 value=json.loads(APPROVAL.read_text(encoding="utf-8"));value.update(changes);path=tmp_path/"approval.json";path.write_text(json.dumps(value),encoding="utf-8");return path

def test_actual_root_admission_is_approved_and_adapter_accepts_it():
 value=json.loads(APPROVAL.read_text(encoding="utf-8"));static=json.loads((ADMISSION_ROOT/"static_validation.json").read_text(encoding="utf-8"));det=json.loads((ADMISSION_ROOT/"sandbox/determinism.json").read_text(encoding="utf-8"))
 assert value["certification_status"]=="APPROVED" and value["source_execution_parent"]==0
 assert static["passed"] and static["context_keys"]==[] and static["imports"]==[]
 assert det["worker_starts"]==3 and len(det["decision_hashes"])==17 and len(set(det["decision_hashes"]))==1 and not det["unexpected_files"]
 assert ProductionVerifierArtifactAdapter().resolve(node(),APPROVAL).verifier_id==ROOT_VERIFIER_ID

def test_root_admission_rejects_tampered_source(tmp_path):
 changed=tmp_path/"verifier.py";changed.write_text(SOURCE.read_text(encoding="utf-8")+"\n",encoding="utf-8")
 with pytest.raises(ProductionAdapterError):ProductionVerifierArtifactAdapter().resolve(node(changed),APPROVAL)

@pytest.mark.parametrize("changes",[
 {"protocol_version":"other"},{"production_provenance_hash":"0"*64},{"context_schema_version":"verifier-context-v1"},
 {"static_validator_version":"other"},{"sandbox_config_hash":"0"*64},{"sandbox_profile":"full_certification"},
])
def test_root_admission_rejects_wrong_binding(tmp_path,changes):
 with pytest.raises(ProductionAdapterError):ProductionVerifierArtifactAdapter().resolve(node(),mutate_approval(tmp_path,**changes))

def test_stable_admission_identity_is_reproducible():
 value=json.loads(APPROVAL.read_text(encoding="utf-8"))
 identity={k:value[k] for k in ("verifier_id","source_sha256","protocol_version","production_provenance_hash","context_schema_version","static_validator_version","static_validation_report_hash","sandbox_profile","sandbox_config_hash","sandbox_validation_report_hash")}
 assert value["admission_id"]=="sha256:"+hash_json(identity)
