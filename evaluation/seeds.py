from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class SeedEntry:
    seed_id: int
    experiment_seed: int
    env_seed: int
    model_seed: int

    @classmethod
    def paired(cls, seed: int) -> "SeedEntry":
        return cls(seed, seed, seed, seed)

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


CANONICAL_SEED_SPLITS: dict[str, tuple[SeedEntry, ...]] = {
    "train": tuple(SeedEntry.paired(seed) for seed in range(1000, 1010)),
    "validation": tuple(SeedEntry.paired(seed) for seed in range(2000, 2005)),
    "test": tuple(SeedEntry.paired(seed) for seed in range(3000, 3005)),
}


def validate_seed_splits(splits=CANONICAL_SEED_SPLITS) -> None:
    expected = {"train": 10, "validation": 5, "test": 5}
    ids: dict[str, set[int]] = {}
    for name, count in expected.items():
        entries = splits[name]
        values = [entry.seed_id for entry in entries]
        if len(entries) != count or len(values) != len(set(values)):
            raise ValueError(f"invalid {name} seed split")
        ids[name] = set(values)
    if ids["train"] & ids["validation"] or ids["train"] & ids["test"] or ids["validation"] & ids["test"]:
        raise ValueError("seed splits must be pairwise disjoint")


validate_seed_splits()
