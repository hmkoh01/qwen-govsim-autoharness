from pathlib import Path
import json,sys
W=Path(__file__).resolve().parents[2];sys.path[:0]=[str(W),str(W/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.search.finalization import finalize_production_synthesis
T=W/"GO/outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96"
if __name__=="__main__":print(json.dumps(finalize_production_synthesis(W,T),ensure_ascii=False,indent=2))
