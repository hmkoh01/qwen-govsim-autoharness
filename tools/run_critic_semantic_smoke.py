from __future__ import annotations

import json
import sys
from pathlib import Path

WORKSPACE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(WORKSPACE/"govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()

from GO.critic import QwenCriticRunner
from GO.mutation.bundle_loader import load_evidence_bundle


def main():
    bundle_path=WORKSPACE/"GO/outputs/critics/root_collapse_fixture_qwen3_8b_critic_v1/input_bundle.json"
    bundle=load_evidence_bundle(bundle_path)
    diagnosis,root,metadata=QwenCriticRunner().diagnose(bundle,critic_run_id="root_collapse_constrained_refs_critic_only_v1")
    print(json.dumps({"root":str(root),"bundle_hash":bundle.sha256(),"verifier_id":bundle.verifier_id,
        "diagnosis_id":diagnosis.stable_id(),"diagnosis_bundle_hash":diagnosis.input_bundle_hash,
        "diagnosis_verifier_id":diagnosis.verifier_id,"metadata":metadata},ensure_ascii=False,indent=2))


if __name__=="__main__":main()
