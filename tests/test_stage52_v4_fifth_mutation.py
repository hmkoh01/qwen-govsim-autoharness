from GO.search.thompson import thompson_parameters
def test_fifth_v4_posterior():assert thompson_parameters(.475,4)==(1.475,5.525)
def test_stage51_is_exact_fifth_selection_boundary():
 import json
 from pathlib import Path
 from GO.search.production_recovery import selector_rng_hash
 root=Path(__file__).resolve().parents[2]/"GO/outputs/production_search/ee3521392d651751c183aea2ca95002587cc68f1f6989f7dab3f31c754bde2a4/stage51"
 state=json.loads((root/"orchestrator_state.json").read_text(encoding="utf-8"));selector=json.loads((root/"selector_state.json").read_text(encoding="utf-8"))
 assert (state["selection_count"],state["physical_selector_invocation_count_observed"],state["discarded_selector_invocation_count"])==(4,4,0)
 assert selector_rng_hash(selector)=="1cf3c0f272a1837748944b6a22ad1a95d7fa45c92c4e04a7f69c1907aecc2e6d"
