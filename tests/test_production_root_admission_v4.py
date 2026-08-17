import json,shutil
from pathlib import Path
import pytest
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionAdapterError
from GO.protocols import production_training_v3 as v3
from GO.protocols.production_training_v4 import *
from GO.tools.certify_production_root_v4 import OUTPUT,verify_existing,ProductionAdmissionIntegrityError
ROOT=Path(__file__).resolve().parents[2];SOURCE=ROOT/"GO/verifiers/root/verifier.py";V1=ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff70367f87c5fcb7dcae51f968b99a2c5acd6/production_admission.json" if False else ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json";V2=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json";V3=ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json";V4=OUTPUT/"production_admission.json"
def node(path=SOURCE):return type("Node",(),{"source_artifact_ref":str(path),"verifier_id":ROOT_VERIFIER_ID})()
def adapter(protocol=PROTOCOL_VERSION,prov=None,tree=None,context=CONTEXT_SCHEMA_VERSION,validator=STATIC_VALIDATOR_VERSION,sandbox=SANDBOX_CONFIG_HASH):return ProtocolBoundVerifierArtifactAdapter(protocol_version=protocol,provenance_hash=prov or production_provenance_hash(ROOT),tree_id=tree or production_tree_id(ROOT),context_schema_version=context,static_validator_version=validator,sandbox_config_hash=sandbox)
def test_v4_adapter_approved():assert adapter().resolve(node(),V4).verifier_id==ROOT_VERIFIER_ID
def test_cross_protocol_rejections():
 for old in (V1,V2,V3):
  with pytest.raises(ProductionAdapterError):adapter().resolve(node(),old)
 with pytest.raises(ProductionAdapterError):ProtocolBoundVerifierArtifactAdapter(protocol_version=v3.PROTOCOL_VERSION,provenance_hash=v3.production_provenance_hash(ROOT),tree_id=v3.production_tree_id(ROOT),context_schema_version=v3.CONTEXT_SCHEMA_VERSION,static_validator_version=v3.STATIC_VALIDATOR_VERSION,sandbox_config_hash=v3.SANDBOX_CONFIG_HASH).resolve(node(),V4)
@pytest.mark.parametrize("kw",[{"prov":"0"*64},{"tree":v3.production_tree_id(ROOT)},{"context":"verifier-context-v1"},{"validator":"wrong"},{"sandbox":"0"*64},{"protocol":v3.PROTOCOL_VERSION}])
def test_wrong_bindings(kw):
 with pytest.raises(ProductionAdapterError):adapter(**kw).resolve(node(),V4)
def test_tampered_source(tmp_path):
 p=tmp_path/"verifier.py";p.write_text(SOURCE.read_text(encoding="utf-8")+"\n",encoding="utf-8")
 with pytest.raises(ProductionAdapterError):adapter().resolve(node(p),V4)
def test_idempotent_and_conflict(tmp_path):
 assert verify_existing(OUTPUT)["certification_status"]=="APPROVED";copy=tmp_path/"a";shutil.copytree(OUTPUT,copy);(copy/"static_validation.json").write_text("{}",encoding="utf-8")
 with pytest.raises(ProductionAdmissionIntegrityError):verify_existing(copy)
def test_static_sandbox_readiness_and_no_v7_path():
 st=json.loads((OUTPUT/"static_validation.json").read_text());d=json.loads((OUTPUT/"sandbox/determinism.json").read_text());ctx=[json.loads(x) for x in (OUTPUT/"sandbox/synthetic_contexts.jsonl").read_text().splitlines()];r=json.loads((OUTPUT/"V4_ROOT_ADMISSION_READY.json").read_text());forbidden={"condition","agent_id","experiment_seed","env_seed","model_seed","evaluation_id","round_index","attempt_index","protocol_version","tree_id","mutation_id","refiner_version","assembler_version","sandbox_pid"};assert st["passed"] and st["functions"]==["verify"] and st["imports"]==st["context_keys"]==[];assert len(ctx)==10 and not any(set(x)&forbidden for x in ctx) and d["worker_starts"]==d["source_loads"]==3 and d["verify_calls"]==17 and d["runtime_contract_passed"] and not d["unexpected_files"];assert r["status"]=="V4_READY_FOR_TREE_BOOTSTRAP" and not r["tree_initialized"] and r["projected_bootstrap"]["root_n"]==0
