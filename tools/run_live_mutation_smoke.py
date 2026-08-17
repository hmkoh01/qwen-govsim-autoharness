from __future__ import annotations

import json
import sys
from pathlib import Path

WORKSPACE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(WORKSPACE/"govsim"))
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder();install_wandb()

from GO.mutation import EvaluationArtifactRef,MutationPipeline,VerifierArtifact

ROOT_ID="sha256:9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311"


def main():
    source_path=WORKSPACE/"GO/verifiers/root/verifier.py"; source=source_path.read_text(encoding="utf-8")
    parent=VerifierArtifact(ROOT_ID,source,str(source_path.relative_to(WORKSPACE)),None,"trusted_root","not_required",{"role":"permissive_root","accept_all":True})
    bundle=WORKSPACE/"GO/outputs/critics/root_collapse_fixture_qwen3_8b_critic_v1/input_bundle.json"
    evidence=EvaluationArtifactRef("root_collapse_train1000_synthetic_fixture",str(bundle.parent),"train",True,"resource_collapse",12,True,str(bundle))
    result=MutationPipeline().mutate(parent,evidence,1000)
    print(json.dumps(result.to_dict(),ensure_ascii=False,indent=2))


if __name__=="__main__":main()
