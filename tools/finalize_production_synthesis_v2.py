from pathlib import Path
import json,sys
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as _p
from GO.logging.wandb_compat import install as _w
_p();_w()
from GO.search.finalization_v2 import finalize_v2
S=W/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
if __name__=="__main__":print(json.dumps(finalize_v2(W,S),ensure_ascii=False,indent=2))
