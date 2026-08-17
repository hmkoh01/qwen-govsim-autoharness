from pathlib import Path
import json
import sys
WORKSPACE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(WORKSPACE),str(WORKSPACE/"govsim")]
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()
from GO.search.production_recovery import recover_consumed_failure,dry_run_readiness

TREE_ID="sha256:00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96"
MID="sha256:0fa42435dfdc66130ff3176901a66a23aa328398864dfa9244ea4cc859a72464"
RNG="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
ROOT=WORKSPACE/"GO/outputs/production_search"/TREE_ID.removeprefix("sha256:")
def main():
 record=recover_consumed_failure(ROOT,tree_id=TREE_ID,failed_mutation_id=MID,expected_rng_hash=RNG,
   old_storage_layout="tree-nested-full-id-tmp-full-uuid",new_storage_root=WORKSPACE/"GO/pm")
 print(json.dumps({"recovery":record,"readiness":dry_run_readiness(ROOT,failed_mutation_id=MID,expected_rng_hash=RNG)},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
