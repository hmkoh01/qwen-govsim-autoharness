import json,shutil
from pathlib import Path
import pytest
import GO.search.production_bootstrap_v2 as b
from GO.protocols.production_training import PRODUCTION_TREE_ID as V1_TREE
from GO.protocols.production_training_v2 import *

ROOT=Path(__file__).resolve().parents[2];V2ROOT=ROOT/"GO/outputs/production_search"/b.SEARCH_DIR_NAME;V1ROOT=ROOT/"GO/outputs/production_search"/V1_TREE.removeprefix("sha256:");V1AD=ROOT/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
def reject(overrides):
 with pytest.raises(b.ProductionBootstrapV2IntegrityError):b.bootstrap_documents(ROOT,overrides)
def test_completed_bootstrap_exact_state():
 tree=b.read(V2ROOT/"tree_snapshot.json");state=b.read(V2ROOT/"orchestrator_state.json");root=tree["nodes"][0]
 assert tree["tree_id"]==production_tree_id(ROOT) and len(tree["nodes"])==1 and len(tree["evaluations"])==1
 assert (root["role"],root["evaluation_status"],root["train_heuristic"],root["pull_count"])==("PERMISSIVE_INITIALIZATION_ROOT","EVALUATED",.475,0)
 assert state["status"]=="READY_FOR_FIRST_THOMPSON_SELECTION" and state["next_required_action"]=="FIRST_THOMPSON_SELECTION" and state["stop_reason"] is None
def test_empty_journals_and_fresh_selector():
 selector=b.read(V2ROOT/"selector_state.json")
 assert selector["selection_count"]==0 and selector["config"]["rng_seed"]==0
 assert all((V2ROOT/x).read_text(encoding="utf-8")=="" for x in ("selections.jsonl","mutation_starts.jsonl","mutation_results.jsonl"))
def test_cross_protocol_tree_guards():
 with pytest.raises(b.ProductionBootstrapV2IntegrityError):b.load_protocol_tree(V2ROOT,"fishery-synthesis-train-v1",V1_TREE)
 with pytest.raises(b.ProductionBootstrapV2IntegrityError):b.load_protocol_tree(V1ROOT,PROTOCOL_VERSION,production_tree_id(ROOT))
def test_v1_admission_rejected():reject({"admission_path":V1AD})
def test_carry_forward_tamper_rejected(monkeypatch):
 real=b.read
 def altered(path):
  value=real(path)
  if Path(path).name=="fishery_synthesis_train_v2_root_carry_forward.json":value["reuse_allowed"]=False
  return value
 monkeypatch.setattr(b,"read",altered)
 reject({})
@pytest.mark.parametrize("overrides",[{"aggregate_hash":"bad"},{"failure_pool_hash":"bad"},{"root_h":.5},{"root_n":6},{"failure_usage":{"1000":1}},{"evaluations_consumed":0},{"evaluations_consumed":2},{"mutation_starts":1},{"active_runtime":16067.416137400009},{"selection_count":6}])
def test_initial_state_tamper_rejected(overrides):reject(overrides)
def test_v1_rng_checkpoint_rejected():
 old=b.read(V1ROOT/"selector_state.json");reject({"selector_state":old})
def test_bootstrap_idempotent_without_rng_advance():
 before=b.read(V2ROOT/"selector_state.json");first=b.bootstrap_v2(ROOT);after=b.read(V2ROOT/"selector_state.json")
 assert first["reused"] and before==after and first["bootstrap_id"]==b.read(V2ROOT/"bootstrap.json")["bootstrap_id"]
def test_conflicting_bootstrap_rejected(tmp_path):
 copy=tmp_path/"tree";shutil.copytree(V2ROOT,copy);tree=b.read(copy/"tree_snapshot.json");tree["nodes"][0]["pull_count"]=1;(copy/"tree_snapshot.json").write_text(json.dumps(tree),encoding="utf-8")
 with pytest.raises(b.ProductionBootstrapV2IntegrityError):b.verify_bootstrap(copy,b.bootstrap_documents(ROOT))
def test_reference_and_budget_are_carry_forward_only():
 ref=b.read(V2ROOT/"root_evaluation_reference.json");usage=b.read(V2ROOT/"failure_usage.json");state=b.read(V2ROOT/"orchestrator_state.json")
 assert ref["source_evaluation_id"]==ROOT_EVALUATION_ID and ref["budget_evaluation_debit"]==1 and ref["budget_active_runtime_debit_seconds"]==15850.547649
 assert [x["seed_id"] for x in usage["entries"]]==list(b.ELIGIBLE_SEEDS) and set(x["usage_count"] for x in usage["entries"])=={0}
 assert state["evaluations_consumed"]==1 and state["mutation_starts"]==0 and state["active_runtime_consumed_seconds"]==15850.547649
