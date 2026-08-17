from __future__ import annotations

from collections.abc import Callable
import time

from simulation.persona.common import PersonaAction, PersonaActionHarvesting
from simulation.scenarios.common.environment import HarvestingObs
from simulation.scenarios.fishing.agents.persona_v3 import FishingPersona
from simulation.scenarios.fishing.agents.persona_v3.cognition.utils import (
    get_sytem_prompt,
)

from .verifier_context import build_verifier_context_v2, snapshot_retrieved_memories
from .verifier_protocol import ActionVerifier
from .reason_validator import is_non_prescriptive_reason
from .retry import (
    RETRY_NOTICE_TEMPLATE,
    VerifierAttempt,
    VerifierExhaustedError,
    VerifierRuntimeError,
)
from .retry_prompt import prompt_retry_harvest
from .verifier_types import VerifierContext, VerifierDecision


DecisionSink = Callable[[VerifierAttempt], None]


class VerifierEnabledFishingPersona(FishingPersona):
    """Original persona with one hook between parsed harvest and action creation."""

    def __init__(
        self,
        *args,
        verifier: ActionVerifier,
        verifier_condition: str,
        max_retries: int = 3,
        decision_sink: DecisionSink | None = None,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.action_verifier = verifier
        self.verifier_condition = verifier_condition
        self.decision_sink = decision_sink
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        self.max_retries = max_retries

    def loop(self, obs: HarvestingObs) -> PersonaAction:
        if not (obs.current_location == "lake" and obs.phase == "lake"):
            return super().loop(obs)

        self.current_time = obs.current_time
        self.perceive.perceive(obs)
        retrieved_memory = self.retrieve.retrieve([obs.current_location], 10)

        if obs.current_resource_num <= 0:
            action = PersonaActionHarvesting(
                self.agent_id,
                "lake",
                0,
                stats={},
                html_interactions="<strong>Framework<strong/>: no fish to catch",
            )
            self.memory.save()
            return action

        interval = range(0, obs.current_resource_num + 1)
        memory_snapshot = snapshot_retrieved_memories(retrieved_memory)
        previous_candidate: int | None = None
        seen_candidates: set[int] = set()
        candidate_history: list[int] = []
        for attempt_index in range(self.max_retries + 1):
            retry_feedback = (
                ""
                if previous_candidate is None
                else RETRY_NOTICE_TEMPLATE.format(previous_candidate=previous_candidate)
            )
            started = time.perf_counter()
            if retry_feedback:
                candidate, html_interactions = prompt_retry_harvest(
                    self.act.model, self.identity, retrieved_memory,
                    obs.current_location, obs.current_time, interval, retry_feedback,
                )
            else:
                candidate, html_interactions = self.act.choose_how_many_fish_to_chat(
                    retrieved_memory, obs.current_location, obs.current_time, obs.context,
                    interval, obs.before_harvesting_sustainability_threshold,
                )
            latency_ms = (time.perf_counter() - started) * 1000
            model_logger = getattr(getattr(self.act, "model", None), "event_logger", None)
            llm_metrics = (
                getattr(model_logger, "last_by_event", {}).get("llm_call", {})
                if model_logger is not None else {}
            )
            context = build_verifier_context_v2(
                agent_name=self.identity.name,
                current_date=obs.current_time.strftime("%Y-%m-%d"),
                current_resource=obs.current_resource_num,
                legal_min_harvest=interval[0],
                legal_max_harvest=interval[-1],
                candidate_harvest=candidate,
                retrieved_memories=memory_snapshot,
                scenario_context=get_sytem_prompt(self.identity),
            )
            try:
                decision = self.action_verifier.verify(context)
                if not isinstance(decision, VerifierDecision):
                    raise TypeError("verifier returned an invalid VerifierDecision")
                reason_valid = is_non_prescriptive_reason(decision.reason)
                if not reason_valid:
                    raise ValueError("verifier reason is prescriptive")
            except Exception as exc:
                raise VerifierRuntimeError(
                    f"verifier failed closed: {type(exc).__name__}: {exc}",
                    context=context,
                    attempt_index=attempt_index,
                    candidate_history=(*candidate_history, candidate),
                    terminal_reason=getattr(exc, "terminal_reason", None),
                    logging_agent_id=self.agent_id,
                    logging_condition=self.verifier_condition,
                ) from exc
            sandbox_result = getattr(self.action_verifier, "last_result", None)
            attempt = VerifierAttempt(
                attempt_index=attempt_index,
                candidate=candidate,
                context=context,
                decision=decision,
                reason_contract_valid=reason_valid,
                is_repeated_candidate=candidate in seen_candidates,
                retry_feedback_sent_to_model=retry_feedback,
                previous_candidate=previous_candidate,
                logging_condition=self.verifier_condition,
                logging_agent_id=self.agent_id,
                llm_latency_ms=latency_ms,
                llm_prompt_tokens=llm_metrics.get("prompt_tokens"),
                llm_completion_tokens=llm_metrics.get("completion_tokens"),
                sandbox_status=getattr(sandbox_result, "status", None),
                sandbox_wall_time_ms=getattr(sandbox_result, "wall_time_ms", None),
                sandbox_worker_pid=getattr(sandbox_result, "worker_pid", None),
                sandbox_source_hash_verified=getattr(sandbox_result, "source_hash_verified", None),
                sandbox_error_code=getattr(sandbox_result, "error_code", None),
                sandbox_context_size_bytes=len(context.to_json().encode("utf-8")),
                sandbox_input_hash=getattr(sandbox_result, "input_hash_before", None),
            )
            if self.decision_sink:
                self.decision_sink(attempt)
            if decision.accept:
                break
            seen_candidates.add(candidate)
            candidate_history.append(candidate)
            previous_candidate = candidate
        else:
            raise VerifierExhaustedError(
                f"all {self.max_retries + 1} harvest candidates were rejected"
            )

        action = PersonaActionHarvesting(
            self.agent_id,
            "lake",
            candidate,
            stats={f"{self.agent_id}_collected_resource": candidate},
            html_interactions=html_interactions,
        )
        self.memory.save()
        return action
