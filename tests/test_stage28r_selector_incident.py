import json,shutil
from pathlib import Path
import pytest
from GO.search.selection_transaction import *
from GO.search.selector_incident import *
from GO.search.thompson import ThompsonNodeSelector
from GO.search.tree import HypothesisTree
from GO.protocols.production_training_v2 import ROOT_VERIFIER_ID,ROOT_EVALUATION_ID

ROOT=Path(__file__).resolve().parents[2];SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
class CountingSelector:
 def __init__(self,base):self.base=base;self.calls=0
 def select(self,tree):self.calls+=1;return self.base.select(tree)
 def checkpoint(self):return self.base.checkpoint()
def tree():
 t=HypothesisTree("t","c");n=t.create_root(ROOT_VERIFIER_ID,"root.py");t.record_train_evaluation(n.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0);return t
@pytest.mark.parametrize("failure",[lambda _:(_ for _ in ()).throw(NameError("missing prompt constant")),lambda _:(_ for _ in ()).throw(ImportError("mutation builder"))])
def test_dependency_failure_precedes_selector(failure):
 s=CountingSelector(ThompsonNodeSelector())
 with pytest.raises(LiveMutationDependencyError):prepare_live_mutation_dependencies(ROOT,symbol_probe=failure)
 assert s.calls==0
def test_storage_failure_precedes_selector():
 class Broken:
  class S:
   def preflight(self,_):raise OSError("planner unavailable")
  artifact_storage=S()
 s=CountingSelector(ThompsonNodeSelector())
 with pytest.raises(LiveMutationDependencyError):prepare_live_mutation_dependencies(ROOT,storage_factory=lambda:Broken())
 assert s.calls==0
def test_preflight_ready_without_selection():assert prepare_live_mutation_dependencies(ROOT).status=="READY"
def test_selection_is_immediately_durable_and_double_call_blocked(tmp_path):
 s=CountingSelector(ThompsonNodeSelector());tx=DurableSelectionTransaction(tmp_path);record=tx.select_and_commit(s,tree())
 assert s.calls==1 and record["status"]=="PENDING_MUTATION" and (tmp_path/"selector_state.json").exists()
 with pytest.raises(DuplicateSelectorInvocationError):tx.select_and_commit(s,tree())
 assert s.calls==1
def test_crash_after_durable_resumes_without_resample(tmp_path):
 s=CountingSelector(ThompsonNodeSelector());tx=DurableSelectionTransaction(tmp_path)
 with pytest.raises(SimulatedPostSelectionCrash):tx.select_and_commit(s,tree(),crash_after_durable=True)
 saved=json.loads((tmp_path/"selector_state.json").read_text());resume=DurableSelectionTransaction(tmp_path);record=resume.resume_pending()
 assert s.calls==1 and saved["selection_count"]==1 and record["rng_state_after_hash"]=="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
 with pytest.raises(DuplicateSelectorInvocationError):resume.select_and_commit(s,tree())
 assert s.calls==1
def test_preselector_crash_preserves_rng():
 selector=ThompsonNodeSelector();before=selector.checkpoint()
 with pytest.raises(LiveMutationDependencyError):prepare_live_mutation_dependencies(ROOT,writer_probe=lambda:(_ for _ in ()).throw(OSError("writer")))
 assert selector.checkpoint()==before
def test_incident_exact_rerun_is_idempotent():
 first=audit_stage28_incident(SEARCH);second=audit_stage28_incident(SEARCH);assert first==second and first["physical_selector_invocations_observed"]==3 and first["committed_selector_invocations"]==1
def test_incident_conflict_rejected(tmp_path):
 copy=tmp_path/"search";shutil.copytree(SEARCH,copy);p=copy/"runtime/incidents.jsonl";row=json.loads(p.read_text());row["discarded_non_durable_invocations"]=3;p.write_text(json.dumps(row)+"\n")
 with pytest.raises(SelectorIncidentIntegrityError):audit_stage28_incident(copy)
def test_recovery_preserves_committed_state():
 tree_doc=read(SEARCH/"runtime/tree_snapshot.json");state=read(SEARCH/"runtime/orchestrator_state.json");usage=read(SEARCH/"runtime/failure_usage.json");result=lines(SEARCH/"runtime/mutation_results.jsonl")[0]
 assert tree_doc["nodes"][0]["pull_count"]==1 and tree_doc["nodes"][0]["train_heuristic"]==.475 and len(tree_doc["nodes"])==1
 assert state["selection_count"]==state["mutation_starts"]==state["completed_mutations"]==1 and state["evaluations_consumed"]==1 and state["active_runtime_consumed_seconds"]==15861.081165399999
 assert usage["counts"]["1000"]==1 and result["mutation_id"]=="sha256:d453c1a0c48678ff900b65a246fbb70367f87c5fcb7dcae51f968b99a2c5acd6" and result["status"]=="CRITIC_FAILED"
def test_unmeasured_runtime_is_explicit():
 incident=lines(SEARCH/"runtime/incidents.jsonl")[0];assert incident["unmeasured_precommit_selector_compute"] and incident["runtime_debit_added_seconds"]==0 and incident["runtime_debit_reason"]=="NO_TRUSTWORTHY_DURATION_SOURCE"
