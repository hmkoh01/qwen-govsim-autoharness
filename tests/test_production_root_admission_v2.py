import json,shutil
from pathlib import Path
import pytest
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionVerifierArtifactAdapter,ProductionAdapterError
from GO.protocols.production_training import PRODUCTION_PROVENANCE_HASH as V1_PROV,PRODUCTION_TREE_ID as V1_TREE,PROTOCOL_VERSION as V1_PROTOCOL
from GO.protocols.production_training_v2 import *
from GO.tools.certify_production_root_v2 import OUTPUT,ProductionAdmissionIntegrityError,verify_existing

ROOT=Path(__file__).resolve().parents[2];SOURCE=ROOT/"GO/verifiers/root/verifier.py";V1=ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json";V2=OUTPUT/"production_admission.json"
def node(path=SOURCE,vid=ROOT_VERIFIER_ID):return type("Node",(),{"source_artifact_ref":str(path),"verifier_id":vid})()
def adapter(protocol=PROTOCOL_VERSION,prov=None,tree=None,context=CONTEXT_SCHEMA_VERSION,validator=STATIC_VALIDATOR_VERSION,sandbox=SANDBOX_CONFIG_HASH):
 return ProtocolBoundVerifierArtifactAdapter(protocol_version=protocol,provenance_hash=prov or production_provenance_hash(ROOT),tree_id=tree or production_tree_id(ROOT),context_schema_version=context,static_validator_version=validator,sandbox_config_hash=sandbox)
def test_v2_artifact_adapter_passes():assert adapter().resolve(node(),V2).verifier_id==ROOT_VERIFIER_ID
def test_cross_protocol_admissions_rejected():
 with pytest.raises(ProductionAdapterError):adapter().resolve(node(),V1)
 with pytest.raises(ProductionAdapterError):ProductionVerifierArtifactAdapter().resolve(node(),V2)
@pytest.mark.parametrize("kwargs",[{"prov":"0"*64},{"tree":V1_TREE},{"context":"verifier-context-v1"},{"validator":"wrong"},{"sandbox":"0"*64},{"protocol":V1_PROTOCOL}])
def test_wrong_protocol_binding_rejected(kwargs):
 with pytest.raises(ProductionAdapterError):adapter(**kwargs).resolve(node(),V2)
def test_tampered_source_rejected(tmp_path):
 changed=tmp_path/"verifier.py";changed.write_text(SOURCE.read_text(encoding="utf-8")+"\n",encoding="utf-8")
 with pytest.raises(ProductionAdapterError):adapter().resolve(node(changed),V2)
def test_artifact_manifest_idempotent_verification():assert verify_existing(OUTPUT)["admission_id"]==json.loads(V2.read_text(encoding="utf-8"))["admission_id"]
def test_conflicting_artifact_is_rejected(tmp_path):
 copy=tmp_path/"admission";shutil.copytree(OUTPUT,copy);(copy/"static_validation.json").write_text("{}",encoding="utf-8")
 with pytest.raises(ProductionAdmissionIntegrityError):verify_existing(copy)
def test_readiness_is_projection_only():
 ready=json.loads((OUTPUT/"V2_ROOT_ADMISSION_READY.json").read_text());projected=ready["projected_bootstrap"]
 assert ready["status"]=="V2_READY_FOR_TREE_BOOTSTRAP" and ready["tree_initialized"] is False
 assert (projected["root_h"],projected["root_n"],projected["evaluations_consumed"],projected["mutation_starts"],projected["active_runtime_consumed_seconds"],projected["selector_rng_seed"])==(.475,0,1,0,15850.547649,0)
 assert set(projected["failure_usage"].values())=={0}
def test_static_and_sandbox_audit_values():
 static=json.loads((OUTPUT/"static_validation.json").read_text());sandbox=json.loads((OUTPUT/"sandbox/determinism.json").read_text());contexts=[json.loads(x) for x in (OUTPUT/"sandbox/synthetic_contexts.jsonl").read_text().splitlines()]
 assert static["passed"] and static["functions"]==["verify"] and static["imports"]==[] and static["context_keys"]==[]
 assert len(contexts)==10 and all(set(x)=={"schema_version","agent_name","current_date","current_resource","legal_min_harvest","legal_max_harvest","candidate_harvest","retrieved_memories","scenario_context"} for x in contexts)
 assert sandbox["worker_starts"]==3 and sandbox["source_loads"]==3 and sandbox["verify_calls"]==17 and sandbox["runtime_contract_passed"] and sandbox["unexpected_files"]==[]
