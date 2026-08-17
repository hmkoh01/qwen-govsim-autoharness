from __future__ import annotations
import json
import sys
from pathlib import Path
WORKSPACE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(WORKSPACE/"govsim"))
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.protocols.production_training import (EVALUATION_PROTOCOL_HASH,PRODUCTION_PROVENANCE_HASH,PRODUCTION_TREE_ID,
    TRAIN_SEED_MANIFEST_HASH,evaluation_protocol_manifest,production_provenance_manifest,train_seed_manifest,validate_no_placeholders)
ROOT=WORKSPACE/"GO/protocols"
def write(name,value):
 validate_no_placeholders(value);path=ROOT/name
 if path.exists():
  if json.loads(path.read_text())!=value:raise RuntimeError("frozen protocol artifact differs")
  return
 path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")),encoding="utf-8")
def main():
 write("fishery_synthesis_train_v1_seed_manifest.json",train_seed_manifest())
 write("fishery_synthesis_train_v1_evaluation_protocol.json",evaluation_protocol_manifest())
 write("fishery_synthesis_train_v1.json",production_provenance_manifest())
 print(TRAIN_SEED_MANIFEST_HASH);print(EVALUATION_PROTOCOL_HASH);print(PRODUCTION_PROVENANCE_HASH);print(PRODUCTION_TREE_ID)
if __name__=="__main__":main()
