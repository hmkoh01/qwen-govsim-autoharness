from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.search.production_bootstrap_v2 import bootstrap_v2
if __name__=="__main__":print(canonical_json(bootstrap_v2(ROOT)))
