from GO.search.production_recovery import selector_rng_hash
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters

def test_second_v4_posterior():assert thompson_parameters(.475,1)==(1.475,2.525)

def _workspace():
 from pathlib import Path
 return Path(__file__).resolve().parents[2]

def test_second_v4_rng_sentinel_from_restored_first_checkpoint():
 import json
 workspace=_workspace()
 path=workspace/"GO/outputs/production_search/ee3521392d651751c183aea2ca95002587cc68f1f6989f7dab3f31c754bde2a4/stage48/selector_state.json"
 state=json.loads(path.read_text(encoding="utf-8"));assert selector_rng_hash(state)=="cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"

def test_stage48_preflight_only_incident_is_not_accounted():
 import json
 workspace=_workspace()
 state=json.loads((workspace/"GO/outputs/production_search/ee3521392d651751c183aea2ca95002587cc68f1f6989f7dab3f31c754bde2a4/stage48/orchestrator_state.json").read_text(encoding="utf-8"))
 assert (state["selection_count"],state["physical_selector_invocation_count_observed"],state["discarded_selector_invocation_count"],state["completed_mutations"])==(1,1,0,1)
