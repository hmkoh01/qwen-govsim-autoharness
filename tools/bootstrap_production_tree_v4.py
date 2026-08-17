from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.search.production_bootstrap_v4 import bootstrap_v4
if __name__=="__main__":print(json.dumps(bootstrap_v4(ROOT),ensure_ascii=False,indent=2))
