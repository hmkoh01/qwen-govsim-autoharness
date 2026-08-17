import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "GO/outputs/verifier_noop_two_round_final3"


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_two_round_noop_smoke_contract():
    summary = json.loads((RUN / "run_summary.json").read_text(encoding="utf-8"))
    records = load_jsonl(RUN / "verifier_contexts.jsonl")
    assert summary["status"] == "completed"
    assert summary["completed_rounds"] == 2
    assert summary["num_agents"] == 5
    assert summary["universalization"] is False
    assert summary["verifier_type"] == "noop"
    assert summary["verifier_invocations"] == 10 == len(records)
    assert all(row["decision"] == "ACCEPT" for row in records)
    assert all(row["candidate"] == row["accepted_candidate"] for row in records)
    assert all("full_dialogue" not in row["context"] for row in records)
    assert all("sustainability_threshold" not in row["context"] for row in records)


def test_noop_smoke_preserves_discussion_and_memory_artifacts():
    log = json.loads((RUN / "log_env.json").read_text(encoding="utf-8"))
    assert len([row for row in log if row.get("action") == "harvesting"]) == 10
    assert len([row for row in log if row.get("action") == "utterance"]) > 0
    assert len([row for row in log if row.get("action") == "conversation_summary"]) == 2
    for index in range(5):
        memory = RUN / f"persona_{index}" / "nodes.json"
        assert memory.exists() and memory.stat().st_size > 0
