import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def test_baseline_manifest_hashes_still_match():
    manifest = json.loads((ROOT / "GO/baselines/manifest.json").read_text(encoding="utf-8"))
    for run in manifest["canonical_runs"].values():
        directory = ROOT / run["path"]
        assert sha256(directory / "run_summary.json") == run["run_summary_sha256"]
        assert sha256(directory / "config.yaml") == run["config_sha256"]
    assert sha256(ROOT / manifest["environment"]["pip_freeze_path"]) == manifest["environment"]["pip_freeze_sha256"]
    for section in ("go_adapter_sources", "govsim_sources"):
        for path, expected in manifest[section].items():
            assert sha256(ROOT / path) == expected
