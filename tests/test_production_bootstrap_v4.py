import json,shutil
from pathlib import Path
import pytest
import GO.search.production_bootstrap_v4 as b
from GO.protocols.production_training import PRODUCTION_TREE_ID as V1_TREE
from GO.protocols.production_training_v2 import production_tree_id as v2tree
from GO.protocols.production_training_v3 import production_tree_id as v3tree
from GO.protocols.production_training_v4 import *
ROOT=Path(__file__).resolve().parents[2];V4ROOT=ROOT/"GO/outputs/production_search"/production_tree_id(ROOT).removeprefix("sha256:");OLD=[ROOT/"GO/outputs/production_search"/x.removeprefix("sha256:") for x in (V1_TREE,v2tree(ROOT),v3tree(ROOT))];ADS=[ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",ROOT/"GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"]
def reject(o):
 with pytest.raises(b.ProductionBootstrapV4IntegrityError):b.bootstrap_documents(ROOT,o)
def test_exact_bootstrap_tree_state():
 t=b.read(V4ROOT/"tree_snapshot.json");s=b.read(V4ROOT/"orchestrator_state.json");r=t["nodes"][0];assert len(t["nodes"])==len(t["evaluations"])==1 and (r["role"],r["evaluation_status"],r["train_heuristic"],r["pull_count"])==("PERMISSIVE_INITIALIZATION_ROOT","EVALUATED",.475,0) and s["status"]=="READY_FOR_FIRST_THOMPSON_SELECTION" and s["stop_reason"] is None and s["next_required_action"]=="FIRST_THOMPSON_SELECTION" and not any(s[x] for x in ("pending_selection","pending_mutation","pending_recovery","pending_child_evaluation"))
def test_fresh_selector_empty_journals_and_projection():
 q=b.read(V4ROOT/"selector_state.json");assert q["selection_count"]==0 and q["config"]["rng_seed"]==0 and b.selector_rng_hash(q)==b.INITIAL_RNG_HASH and b.thompson_parameters(.475,0,1.0)==(1.475,1.525) and all((V4ROOT/x).read_text()=="" for x in ("selections.jsonl","mutation_starts.jsonl","mutation_results.jsonl"))
def test_reference_usage_budgets_and_dormant_operator():
 r=b.read(V4ROOT/"root_evaluation_reference.json");u=b.read(V4ROOT/"failure_usage.json");s=b.read(V4ROOT/"orchestrator_state.json");assert r["source_evaluation_id"]==ROOT_EVALUATION_ID and r["target_protocol_version"]==PROTOCOL_VERSION and [x["seed_id"] for x in u["entries"]]==list(b.ELIGIBLE_SEEDS) and {x["usage_count"] for x in u["entries"]}=={0} and (s["evaluations_consumed"],s["mutation_starts"],s["active_runtime_consumed_seconds"])==(1,0,15850.547649) and s["selection_count"]==s["physical_selector_invocation_count_observed"]==0
def test_cross_protocol_guards():
 for old in OLD:
  with pytest.raises(b.ProductionBootstrapV4IntegrityError):b.load_protocol_tree(old,PROTOCOL_VERSION,production_tree_id(ROOT))
 with pytest.raises(b.ProductionBootstrapV4IntegrityError):b.load_protocol_tree(V4ROOT,"fishery-synthesis-train-v3",v3tree(ROOT))
@pytest.mark.parametrize("path",ADS)
def test_old_admissions_rejected(path):reject({"admission_path":path})
def test_certificate_tamper(monkeypatch):
 old=b.read
 def altered(path):
  v=old(path)
  if Path(path).name=="fishery_synthesis_train_v4_root_carry_forward.json":v["reuse_allowed"]=False
  return v
 monkeypatch.setattr(b,"read",altered);reject({})
@pytest.mark.parametrize("o",[{"aggregate_hash":"bad"},{"failure_pool_hash":"bad"},{"root_h":.5},{"root_n":1},{"root_role":"LEARNED"},{"root_status":"PENDING_EVALUATION"},{"seed_count":9},{"eligible_count":6},{"failure_usage":{"1000":1}},{"evaluations_consumed":0},{"max_evaluations":8},{"mutation_starts":1},{"max_mutations":7},{"active_runtime":16031.34284350001},{"selector_seed":1},{"selector_c":2.0},{"selection_count":1}])
def test_initial_tamper(o):reject(o)
def test_rng_contamination():
 for old in (OLD[0]/"selector_state.json",OLD[1]/"stage33/selector_state.json",OLD[2]/"stage43/selector_state.json"):reject({"selector_state":b.read(old)})
def test_idempotent_without_rng_advance():
 before=b.read(V4ROOT/"selector_state.json");x=b.bootstrap_v4(ROOT);assert x["reused"] and before==b.read(V4ROOT/"selector_state.json") and x["bootstrap_id"]==b.read(V4ROOT/"bootstrap.json")["bootstrap_id"]
def test_conflict(tmp_path):
 c=tmp_path/"tree";shutil.copytree(V4ROOT,c);t=b.read(c/"tree_snapshot.json");t["nodes"][0]["pull_count"]=1;(c/"tree_snapshot.json").write_text(json.dumps(t))
 with pytest.raises(b.ProductionBootstrapV4IntegrityError):b.verify_bootstrap(c,b.bootstrap_documents(ROOT))
