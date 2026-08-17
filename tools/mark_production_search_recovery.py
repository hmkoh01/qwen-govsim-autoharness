from __future__ import annotations
import hashlib,json
from pathlib import Path
def canonical_json(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"))
ROOT=Path(__file__).resolve().parents[1]/"outputs/production_search/00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96"
def main():
 state_path=ROOT/"orchestrator_state.json";checkpoint_path=ROOT/"checkpoint.json"
 state=json.loads(state_path.read_text(encoding="utf-8"));checkpoint=json.loads(checkpoint_path.read_text(encoding="utf-8"))
 if state.get("status")!="PAUSED" or state.get("pause_reason")!="MANUAL_STAGE_BOUNDARY" or checkpoint.get("orchestrator_state_hash")!="ad97964556d09d5caa1506cb1ed572a787f4efbd5535b0fe4fc38943b0014103":raise RuntimeError("unexpected search checkpoint; refuse correction")
 state.update(status="FAILED",pause_reason="PIPELINE_ERROR",next_required_action="EXPLICIT_RECOVERY_REQUIRED")
 checkpoint["orchestrator_state_hash"]=hashlib.sha256(canonical_json(state).encode()).hexdigest()
 for path,value in ((state_path,state),(checkpoint_path,checkpoint)):
  tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(canonical_json(value),encoding="utf-8");tmp.replace(path)
 print(checkpoint["orchestrator_state_hash"])
if __name__=="__main__":main()
