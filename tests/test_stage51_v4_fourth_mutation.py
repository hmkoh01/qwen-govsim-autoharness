from GO.search.thompson import thompson_parameters
def test_fourth_v4_posterior():assert thompson_parameters(.475,3)==(1.475,4.525)
def test_stage50_is_exact_fourth_selection_boundary():
 import json
 from pathlib import Path
 from GO.search.production_recovery import selector_rng_hash
 root=Path(__file__).resolve().parents[2]/"GO/outputs/production_search/ee3521392d651751c183aea2ca95002587cc68f1f6989f7dab3f31c754bde2a4/stage50"
 state=json.loads((root/"orchestrator_state.json").read_text(encoding="utf-8"));selector=json.loads((root/"selector_state.json").read_text(encoding="utf-8"))
 assert (state["selection_count"],state["physical_selector_invocation_count_observed"],state["discarded_selector_invocation_count"])==(3,3,0)
 assert selector_rng_hash(selector)=="1244f7f4a884dd53d5f3a15019b07f653b78fb36ff6df31df79d922866fdaee4"
