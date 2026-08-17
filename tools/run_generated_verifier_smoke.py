from __future__ import annotations

import json
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKSPACE / "govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder(); install_wandb()

from GO.evaluation import CANONICAL_SEED_SPLITS, RolloutEvaluator
from GO.sandbox import SandboxedGeneratedVerifierFactory

VERIFIER_ID = "sha256:9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11"
EVALUATION_ID = "candidate_9af66c_train1000_two_round_integration_smoke"


def main():
    factory = SandboxedGeneratedVerifierFactory(
        WORKSPACE / "GO/outputs/refiners/root_collapse_structured_refiner_attempt_3/candidate_verifier.py",
        VERIFIER_ID,
        WORKSPACE / "GO/configs/sandbox.yaml",
        WORKSPACE / "GO/outputs/sandbox/verifier_9af66c74bca14c4d595853981c321dfc6e216e505201b98ee0d1e06a9ae26d11/summary.json",
        "sha256:9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311",
    )
    episodes, aggregate, root = RolloutEvaluator().evaluate_verifier(
        factory, VERIFIER_ID, "train", profile="smoke", max_rounds=2,
        seeds=[CANONICAL_SEED_SPLITS["train"][0]], evaluation_id=EVALUATION_ID,
    )
    print(json.dumps({"root":str(root), "episode":episodes[0].to_dict(), "aggregate":aggregate.to_dict()}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
