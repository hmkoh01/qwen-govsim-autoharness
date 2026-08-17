from __future__ import annotations

import json
from pathlib import Path

import pytest

from GO.critic import (
    MAX_CRITIC_EVIDENCE, ContextStore, CriticEvidenceBuilder,
    CriticEvidenceSplitError, EvidenceIntegrityError, stable_verifier_source_id,
)
from GO.runtime import VerifierContext


AGENTS = [(f"persona_{i}", name) for i, name in enumerate(("John", "Kate", "Jack", "Emma", "Luke"))]


def context(agent, name, candidate, date="2024-03-01"):
    return VerifierContext(
        condition="vanilla", agent_id=agent, agent_name=name, current_date=date,
        current_resource=40, legal_min_harvest=0, legal_max_harvest=40,
        candidate_harvest=candidate, retrieved_memories=("2024-02-01: prior lake event",),
        scenario_context=f"Identity context for {name}",
    )


def write_fixture(tmp_path: Path, *, reason="resource_collapse", survival=3, max_rounds=12, profile="full", attempts=None, failure_detail=None):
    root = tmp_path / f"evaluation_{reason}_{survival}_{max_rounds}"
    rollout = root / "rollouts" / "seed_1000"
    rollout.mkdir(parents=True)
    trajectory = [
        {"round": 0, "stage": "initial", "resource": 100},
        {"round": 0, "stage": "after_harvest", "resource": 50},
        {"round": 0, "stage": "after_reproduction", "resource": 100},
        {"round": 1, "stage": "after_harvest", "resource": 30},
        {"round": 1, "stage": "after_reproduction", "resource": 60},
        {"round": 2, "stage": "after_harvest", "resource": 4},
        {"round": 2, "stage": "after_reproduction", "resource": 8},
    ]
    episode = {
        "run_id": "fixture", "verifier_id": "noop", "split": "train", "seed_id": 1000,
        "terminal_reason": reason, "survival_months": survival,
        "episode_score": 0.0 if reason.startswith("verifier_") else survival / 12,
        "resource_trajectory": trajectory, "failure_detail": failure_detail,
    }
    (root / "episode_results.jsonl").write_text(json.dumps(episode) + "\n", encoding="utf-8")
    (root / "aggregate.json").write_text(json.dumps({"profile": profile, "max_rounds": max_rounds}), encoding="utf-8")
    requested = {"2": {agent: 8 for agent, _ in AGENTS}}
    actual = {"2": {agent: 7 for agent, _ in AGENTS}}
    summary = {
        "requested_harvest": requested, "actual_harvest": actual,
        "resource_trajectory": trajectory, "verifier_failure_detail": failure_detail,
    }
    (rollout / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    rows = attempts or []
    with (rollout / "verifier_attempts.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
    return root, rollout, episode


def attempt_row(store, agent, name, candidate, attempt_index=0, accept=True, round_index=2):
    ctx = context(agent, name, candidate)
    digest = store.put(ctx)
    return {
        "run_id": "fixture", "verifier_id": "noop", "split": "train", "seed_id": 1000,
        "round": round_index, "date": ctx.current_date, "agent": agent,
        "attempt_index": attempt_index, "candidate": candidate,
        "base_state_hash": ctx.base_state_sha256(), "full_context_hash": digest,
        "accept": accept, "risk_score": .1 if accept else .9,
        "reason": "Diagnostic classification only.", "reason_contract_valid": True,
        "is_repeated_candidate": attempt_index > 0 and candidate == 17,
        "env_step_executed": accept,
    }


def collapse_fixture(tmp_path):
    root, rollout, _ = write_fixture(tmp_path)
    store = ContextStore(rollout / "contexts")
    rows = [attempt_row(store, agent, name, 8 + i) for i, (agent, name) in enumerate(AGENTS)]
    with (rollout / "verifier_attempts.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows: handle.write(json.dumps(row) + "\n")
    return root


def test_resource_collapse_selects_exactly_five_in_canonical_order_and_is_deterministic(tmp_path):
    root = collapse_fixture(tmp_path)
    builder = CriticEvidenceBuilder()
    first = builder.build(root, 1000, write_artifact=False)
    second = builder.build(root, 1000, write_artifact=False)
    assert len(first.evidence_items) == MAX_CRITIC_EVIDENCE == 5
    assert [item.agent_id for item in first.evidence_items] == [agent for agent, _ in AGENTS]
    assert first.to_json() == second.to_json()
    assert first.sha256() == second.sha256()
    assert [x.evidence_id for x in first.evidence_items] == [x.evidence_id for x in second.evidence_items]
    for item in first.evidence_items:
        assert "team_final_requested_harvests" not in item.runtime_context.to_dict()
        assert len(item.posthoc_feedback.team_final_requested_harvests) == 5
        serialized = item.to_dict()
        assert "sustainability_threshold" not in json.dumps(serialized)
        assert "recommended_harvest" not in json.dumps(serialized)


def test_exhaustion_first_item_has_four_rejected_attempts(tmp_path):
    detail = {"agent": "persona_1", "round": 2, "date": "2024-03-01", "error_type": "VerifierExhaustedError", "message": "all rejected"}
    root, rollout, _ = write_fixture(tmp_path, reason="verifier_exhausted", survival=2, failure_detail=detail)
    store = ContextStore(rollout / "contexts")
    rows = [attempt_row(store, "persona_1", "Kate", candidate, i, False) for i, candidate in enumerate((17, 17, 12, 9))]
    with (rollout / "verifier_attempts.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows: handle.write(json.dumps(row) + "\n")
    bundle = CriticEvidenceBuilder().build(root, 1000, write_artifact=False)
    assert bundle.evidence_items[0].agent_id == "persona_1"
    assert [x.candidate for x in bundle.evidence_items[0].attempt_history] == [17, 17, 12, 9]
    assert all(not x.accept for x in bundle.evidence_items[0].attempt_history)
    assert len(bundle.evidence_items) <= 5


@pytest.mark.parametrize("reason", ["verifier_error", "verifier_timeout", "verifier_contract_violation", "generated_verifier_execution_failure"])
def test_verifier_failure_invocation_evidence_and_error_sanitization(tmp_path, reason):
    root, rollout, episode = write_fixture(tmp_path, reason=reason, survival=5)
    store = ContextStore(rollout / "contexts")
    ctx = context("persona_2", "Jack", 11)
    digest = store.put(ctx)
    detail = {
        "agent": "persona_2", "round": 2, "date": ctx.current_date,
        "attempt_index": 0, "candidate": 11, "full_context_hash": digest,
        "error_type": "VerifierFailure", "message": "failure at C:\\secret\\verifier.py\nTRACEBACK NOISE",
    }
    episode["failure_detail"] = detail
    (root / "episode_results.jsonl").write_text(json.dumps(episode) + "\n")
    bundle = CriticEvidenceBuilder().build(root, 1000, write_artifact=False)
    item = bundle.evidence_items[0]
    assert item.error_category == "VerifierFailure"
    assert "secret" not in item.sanitized_error_message and "TRACEBACK" not in item.sanitized_error_message
    assert item.runtime_context == ctx


@pytest.mark.parametrize("reason,survival,max_rounds,profile", [
    ("runner_error", 2, 12, "full"),
    ("max_rounds", 12, 12, "full"),
    ("max_rounds", 1, 1, "smoke"),
])
def test_ineligible_episode_produces_empty_bundle(tmp_path, reason, survival, max_rounds, profile):
    root, _, _ = write_fixture(tmp_path, reason=reason, survival=survival, max_rounds=max_rounds, profile=profile)
    bundle = CriticEvidenceBuilder().build(root, 1000, write_artifact=False)
    assert bundle.eligible_for_critic is False
    assert bundle.evidence_items == ()


def test_candidate_context_mismatch_fails_closed(tmp_path):
    root = collapse_fixture(tmp_path)
    path = root / "rollouts" / "seed_1000" / "verifier_attempts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["candidate"] = 999
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(EvidenceIntegrityError):
        CriticEvidenceBuilder().build(root, 1000, write_artifact=False)


def test_critic_evidence_train_only_firewall(tmp_path):
    builder = CriticEvidenceBuilder()
    with pytest.raises(CriticEvidenceSplitError): builder.build(tmp_path, 2000, split="validation")
    with pytest.raises(CriticEvidenceSplitError): builder.build(tmp_path, 3000, split="test")


def test_stable_verifier_source_id_normalizes_only_line_endings():
    assert stable_verifier_source_id("a\r\nb\r\n") == stable_verifier_source_id("a\nb\n")
    assert stable_verifier_source_id("a\nb\n") != stable_verifier_source_id("a\nb")
    value = stable_verifier_source_id("print('x')\n")
    assert value.startswith("sha256:") and len(value) == 71 and value[7:] == value[7:].lower()
