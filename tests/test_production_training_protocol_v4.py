import json
from pathlib import Path
import pytest
from GO.critic.prompt_v5 import parse_critic_v5
from GO.mutation.critic_v5_refiner_v6_renderer import render_v5_diagnosis as r6
from GO.mutation.critic_v5_refiner_v7_renderer import render_v5_diagnosis as r7
from GO.protocols.production_training_v3 import CRITIC_V5_CONFIG as V3C,MUTATION_CONFIG_HASH as V3M
from GO.protocols.production_training_v4 import *
W=Path(__file__).resolve().parents[2]
def test_v4_identity_delta_and_no_placeholders():
 p=production_provenance_manifest(W);assert p["protocol_version"]=="fishery-synthesis-train-v4" and p["predecessor_finalization_id"]==PREDECESSOR["predecessor_finalization_id"] and CRITIC_V5_CONFIG==V3C and MUTATION_CONFIG_HASH!=V3M and production_tree_id(W) not in {"sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96","sha256:28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf",PREDECESSOR["predecessor_tree_id"]};assert not any(x in json.dumps(p).lower() for x in ("tbd","todo","unknown","pending","placeholder","later"))
def test_renderer_target_binding_semantic_and_byte_equivalence():
 d=parse_critic_v5('{"evidence_refs":["E1"],"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":["E1"]}],"desired_safety_properties":["PRESERVE_VALID_LOW_RISK_CANDIDATES"]}',("E1",));assert r6(d)==r7(d) and json.loads(r6(d))==json.loads(r7(d))
def test_critic_v5_frozen_fail_closed_regression():
 valid='{"evidence_refs":["E1"],"failure_mechanisms":[{"mechanism":"AGGRESSIVE_EXTRACTION","evidence_refs":["E1"]}],"desired_safety_properties":["PRESERVE_VALID_LOW_RISK_CANDIDATES"]}';parse_critic_v5(valid,("E1",))
 obj=json.loads(valid);extra={**obj,"extra":1};unknown={**obj,"failure_mechanisms":[{"mechanism":"UNKNOWN","evidence_refs":["E1"]}]};duplicate={**obj,"failure_mechanisms":obj["failure_mechanisms"]*2};duplicate_property={**obj,"desired_safety_properties":obj["desired_safety_properties"]*2}
 for bad in ("not-json",json.dumps(extra),json.dumps(unknown),json.dumps(duplicate),json.dumps(duplicate_property)):
  with pytest.raises(ValueError):parse_critic_v5(bad,("E1",))
def test_projected_clean_state_and_isolation():
 s=projected_initial_state(W);assert s["root_h"]==.475 and s["root_n"]==s["mutation_starts"]==s["selector_selection_count"]==0 and s["evaluations_consumed"]==1 and s["active_runtime_consumed_seconds"]==15850.547649 and all(v==0 for v in s["failure_usage"].values()) and not s["v3_final_rng_carried"] and not s["v3_mutation_runtime_carried"];i=scientific_isolation_manifest();assert i["only_intended_semantic_delta"]=="REFINER_COMPLETE_SOURCE_TRANSPORT"
def test_frozen_documents_match_computed_protocol():
 root=W/"GO/protocols";p=json.loads((root/"fishery_synthesis_train_v4.json").read_text(encoding="utf-8"));f=json.loads((root/"fishery_synthesis_train_v4_freeze.json").read_text(encoding="utf-8"));i=json.loads((root/"fishery_synthesis_train_v4_scientific_isolation.json").read_text(encoding="utf-8"));assert p==production_provenance_manifest(W) and f["production_provenance_hash"]==production_provenance_hash(W) and f["precomputed_tree_id"]==production_tree_id(W) and f["status"]=="FROZEN_BEFORE_EXECUTION" and f["execution_blocker"]=="V4_ROOT_PRODUCTION_ADMISSION_REQUIRED" and not f["tree_initialized"] and not f["root_admission_executed"] and i==scientific_isolation_manifest()
