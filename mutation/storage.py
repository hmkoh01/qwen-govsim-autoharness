from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path


STORAGE_LAYOUT_VERSION = "windows-safe-v1"
DEFAULT_WINDOWS_SAFE_PATH_LIMIT = 240
_MUTATION_ID = re.compile(r"^sha256:([0-9a-f]{64})$")
PLANNED_RELATIVE_PATHS = (
    "status.json", "input/parent_verifier.py", "input/parent.json",
    "input/evaluation_ref.json", "input/evidence_bundle.json",
    "input/critic_prompt_view.json", "critic/generation/metadata.json",
    "critic/generation/diagnosis.json", "critic/generation/raw_response.txt",
    "refiner/generation/metadata.json", "refiner/generation/candidate_verifier.py",
    "refiner/generation/raw_response.txt", "validation/static_validation.json",
    "validation/sandbox_validation.json", "mutation_result.json",
)


class MutationArtifactPathError(ValueError): pass
class MutationArtifactIntegrityError(RuntimeError): pass


def mutation_directory_name(mutation_id: str) -> str:
    match = _MUTATION_ID.fullmatch(mutation_id)
    if not match:
        raise MutationArtifactPathError("mutation ID must be a full lowercase SHA256 ID")
    return match.group(1)


def directory_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class PathPreflight:
    layout_version: str
    threshold: int
    final_root: str
    temp_root: str
    deepest_path: str
    deepest_length: int
    planned_paths: tuple[str, ...]


class MutationArtifactStorage:
    """Transactional mutation storage. Production callers use ``production()``."""

    def __init__(self, root: Path, *, path_limit: int | None = None, short_temps: bool = False):
        self.root = Path(root).resolve()
        self.path_limit = path_limit
        self.short_temps = short_temps

    @classmethod
    def production(cls, workspace: Path, *, path_limit: int = DEFAULT_WINDOWS_SAFE_PATH_LIMIT):
        # Fixed, configured root: callers cannot redirect production writes.
        return cls(Path(workspace).resolve() / "GO" / "pm", path_limit=path_limit, short_temps=True)

    def preflight(self, mutation_id: str, *, temp_token: str = "0123456789abcdef") -> PathPreflight:
        name = mutation_directory_name(mutation_id)
        if not re.fullmatch(r"[0-9a-f]{8,32}", temp_token):
            raise MutationArtifactPathError("invalid temp transaction token")
        final = self.root / name
        temp = self.root / ".tmp" / temp_token if self.short_temps else self.root / f"{name}.tmp-{temp_token}"
        candidates = [final / rel for rel in PLANNED_RELATIVE_PATHS] + [temp / rel for rel in PLANNED_RELATIVE_PATHS]
        deepest = max(candidates, key=lambda p: len(str(p)))
        if self.path_limit is not None and len(str(deepest)) > self.path_limit:
            raise MutationArtifactPathError(f"planned path length {len(str(deepest))} exceeds {self.path_limit}: {deepest}")
        return PathPreflight(STORAGE_LAYOUT_VERSION, self.path_limit or 0, str(final), str(temp), str(deepest), len(str(deepest)), tuple(map(str, candidates)))

    def begin(self, mutation_id: str) -> tuple[Path, Path]:
        token = secrets.token_hex(8)
        plan = self.preflight(mutation_id, temp_token=token)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / ".tmp").mkdir(exist_ok=True) if self.short_temps else None
        final, temp = Path(plan.final_root), Path(plan.temp_root)
        if final.exists():
            raise MutationArtifactIntegrityError(f"immutable mutation artifact already exists: {final}")
        temp.mkdir()
        (temp / "status.json").write_text(json.dumps({"status":"incomplete","storage_layout":STORAGE_LAYOUT_VERSION}), encoding="utf-8")
        return temp, final

    def finalize(self, temp: Path, final: Path) -> None:
        temp, final = Path(temp).resolve(), Path(final).resolve()
        if temp.parent != (self.root / ".tmp").resolve() and self.short_temps:
            raise MutationArtifactPathError("temp directory escaped configured production root")
        if final.parent != self.root:
            raise MutationArtifactPathError("final directory escaped configured artifact root")
        if final.exists():
            if directory_hash(temp) == directory_hash(final):
                # Exact immutable reuse: discard only our uncommitted transaction.
                for p in sorted(temp.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() else p.rmdir()
                temp.rmdir()
                return
            raise MutationArtifactIntegrityError("mutation artifact collision with different content")
        os.replace(temp, final)
