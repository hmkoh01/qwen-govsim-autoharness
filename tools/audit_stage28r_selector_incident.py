from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"govsim")]
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic.evidence_schemas import canonical_json
from GO.search.selector_incident import audit_stage28_incident
SEARCH=ROOT/"GO/outputs/production_search/28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"
if __name__=="__main__":print(canonical_json(audit_stage28_incident(SEARCH)))
