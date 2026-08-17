from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "govsim")]

from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb

install_pathfinder()
install_wandb()

from GO.critic.evidence_schemas import canonical_json
from GO.search.production_bootstrap_v3 import bootstrap_v3


if __name__ == "__main__":
    print(canonical_json(bootstrap_v3(ROOT)))
