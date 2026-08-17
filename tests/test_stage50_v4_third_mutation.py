from GO.search.thompson import thompson_parameters
def test_third_v4_posterior():assert thompson_parameters(.475,2)==(1.475,3.525)
def test_stage49_is_exact_third_selection_boundary():
 import json
 from pathlib import Path
 from GO.search.production_recovery import selector_rng_hash
 w=Path(__file__).resolve().parents[2];root=w/"GO/outputs/production_search/ee3521392d651751c183aea2ca95002587cc68f1f6989f7dab3f31c754bde2a4/stage49"
 state=json.loads((root/"orchestrator_state.json").read_text(encoding="utf-8"));selector=json.loads((root/"selector_state.json").read_text(encoding="utf-8"))
 assert (state["selection_count"],state["physical_selector_invocation_count_observed"],state["discarded_selector_invocation_count"])==(2,2,0)
 assert selector_rng_hash(selector)=="e74c690efba6ce735447ce95bc6841acc9abc50a1070162ddd6bf997979dd128"
