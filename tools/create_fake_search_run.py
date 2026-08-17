from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/"govsim"))
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.mutation import MutationResult
from GO.search import *

def main():
 v=dict(root_verifier_id="synthetic-root",train_seed_manifest_hash="a"*64,evaluation_protocol_hash="b"*64,context_schema_version="verifier-context-v2",static_validator_version="generated-verifier-static-v2-context-v2",sandbox_profile="admission",sandbox_config_hash="c"*64,acting_model_id="fake",acting_model_digest="d"*64,acting_model_config_hash="e"*64,critic_model_id="fake",critic_model_digest="f"*64,critic_config_hash="1"*64,critic_prompt_version="fake-v1",refiner_model_id="fake",refiner_model_digest="2"*64,refiner_config_hash="3"*64,refiner_prompt_version="fake-v1",mutation_config_hash="4"*64,selector_type="thompson",selector_config_hash="5"*64,heuristic_weight=1.0,heuristic_definition_version="survival-centered-v1",baseline_manifest_hash="855f0703776a4407c8121a3a20432e5d2922636e8611b0fbb2361965eeb7720a")
 v["mutation_config_hash"]="6"*64
 provenance=SearchProvenance(**v);tree=HypothesisTree(provenance.tree_id(),provenance.selector_config_hash);tree.create_root("synthetic-root","synthetic/root.py")
 def m(mid,status="SUCCESS",child=None,admitted=True):return MutationResult(mid,status,None,None,None,"$SELECTED",child,False,"eval",0,"bundle",None,None,None,status=="SUCCESS",None,admitted,0,0,0,0,f"fake/{mid}")
 def e(vid,h):return TrainEvaluationResult("eval-"+vid,vid,"train",10,h,12*h,h,0,"a"*64,"b"*64)
 mut=FakeMutationPipeline([m("mA",child="A"),m("mFail","STATIC_VALIDATION_FAILED",admitted=False),m("mB",child="B")]);ev=FakeTrainEvaluator({"synthetic-root":e("synthetic-root",.2),"A":e("A",.6),"B":e("B",.4)})
 out=ROOT/"GO/outputs/search_runs"/provenance.tree_id().removeprefix("sha256:")
 orchestrator=SearchOrchestrator(provenance=provenance,tree=tree,selector=ThompsonNodeSelector(rng_seed=0),mutator=mut,evaluator=ev,budget=SearchBudget(3,4),artifact_path=out,synthetic_or_legacy_test_mode=True)
 result=orchestrator.run(4);print(result.tree_id);print(result.status,result.stop_reason);print(result.final_tree_hash);print(len(mut.calls),len(ev.calls))
if __name__=="__main__":main()
