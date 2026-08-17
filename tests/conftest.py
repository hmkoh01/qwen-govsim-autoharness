from __future__ import annotations

import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
GOVSIM_ROOT = WORKSPACE / "govsim"
sys.path.insert(0, str(WORKSPACE))
sys.path.insert(0, str(GOVSIM_ROOT))

from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb

install_pathfinder()
install_wandb()
