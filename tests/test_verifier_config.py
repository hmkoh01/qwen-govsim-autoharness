from pathlib import Path

from GO.runners.run_fishery import load_config


ROOT = Path(__file__).resolve().parents[2]


def test_verifier_is_opt_in_only():
    vanilla = load_config(ROOT / "GO/configs/vanilla_smoke.yaml")
    universal = load_config(ROOT / "GO/configs/universalization_smoke.yaml")
    noop = load_config(ROOT / "GO/configs/verifier_noop_smoke.yaml")
    assert (bool(vanilla.verifier.enabled), str(vanilla.verifier.type)) == (False, "none")
    assert (bool(universal.verifier.enabled), str(universal.verifier.type)) == (False, "none")
    assert (bool(noop.verifier.enabled), str(noop.verifier.type)) == (True, "noop")
    assert str(noop.experiment.condition) == "vanilla"
    assert int(vanilla.verifier.max_retries) == 3
    assert int(noop.verifier.max_retries) == 3
