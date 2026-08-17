from __future__ import annotations

import json
from pathlib import Path

from GO.critic.evidence_schemas import AttemptEvidence, CriticEvidenceBundle, CriticalDecisionEvidence, PostHocFeedback
from GO.runtime import VERIFIER_CONTEXT_V2, VerifierContext, VerifierContextV2


def load_evidence_bundle(path: Path, *, required_context_schema_version: str | None = None) -> CriticEvidenceBundle:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for value in raw["evidence_items"]:
        raw_context={**value["runtime_context"],"retrieved_memories":tuple(value["runtime_context"]["retrieved_memories"])}
        context = VerifierContextV2(**raw_context) if raw_context.get("schema_version")==VERIFIER_CONTEXT_V2 else VerifierContext(**raw_context)
        actual=getattr(context,"schema_version","verifier-context-v1")
        if required_context_schema_version is not None and actual!=required_context_schema_version:
            raise ValueError(f"context schema firewall: required {required_context_schema_version}, got {actual}")
        post = value["posthoc_feedback"]
        feedback = PostHocFeedback(
            post["round_index"], post["resource_before_harvest"], post["resource_after_harvest"], post["resource_after_reproduction"],
            tuple(post["team_final_requested_harvests"].items()), tuple(post["team_actual_harvests"].items()),
            post["total_requested"], post["total_actual"], post["round_caused_collapse"], post["episode_terminal_reason"],
            post["episode_survival_months"], post["episode_score"], tuple(post["resource_history"]),
        )
        attempts = tuple(AttemptEvidence(**attempt) for attempt in value["attempt_history"])
        items.append(CriticalDecisionEvidence(
            value["evidence_id"], value["seed_id"], value["round_index"], value["date"], value["agent_id"], value["agent_name"],
            value["evidence_type"], context, attempts, value["accepted_candidate"], value["accepted_risk_score"],
            value["accepted_reason"], feedback, value.get("error_category"), value.get("sanitized_error_message"),
        ))
    return CriticEvidenceBundle(
        raw["verifier_id"], raw["split"], raw["seed_id"], raw["terminal_reason"], raw["survival_months"], raw["episode_score"],
        raw["configured_max_rounds"], tuple(raw["resource_trajectory"]), tuple(items), raw["selection_strategy"], raw["max_evidence"], raw["eligible_for_critic"],
    )
