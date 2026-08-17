from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
from omegaconf import DictConfig, OmegaConf

WORKSPACE = Path(__file__).resolve().parents[2]
GOVSIM_ROOT = WORKSPACE / "govsim"
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))
if str(GOVSIM_ROOT) not in sys.path:
    sys.path.insert(0, str(GOVSIM_ROOT))

from GO.adapters.pathfinder_compat import install as install_pathfinder_compat
from GO.logging.wandb_compat import install as install_wandb_compat

install_pathfinder_compat()
install_wandb_compat()

from GO.adapters import OllamaModelAdapter
from GO.logging import EventLogger
from GO.runtime import (
    NoOpVerifier,
    VerifierEnabledFishingPersona,
    VerifierExhaustedError,
    VerifierRuntimeError,
)
from simulation.persona import EmbeddingModel
from simulation.persona.common import PersonaActionHarvesting, PersonaIdentity
from simulation.scenarios.fishing.agents.persona_v3 import FishingPersona
from simulation.scenarios.fishing.agents.persona_v3.cognition import utils as cognition_utils
from simulation.scenarios.fishing.environment import FishingConcurrentEnv


class GpuMonitor:
    def __init__(self, interval_seconds: float = 0.5):
        self.interval_seconds = interval_seconds
        self.samples_mib: list[int] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @staticmethod
    def sample() -> int | None:
        try:
            output = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=5,
            )
            return int(output.strip().splitlines()[0])
        except Exception:
            return None

    def start(self) -> None:
        first = self.sample()
        if first is not None:
            self.samples_mib.append(first)

        def run() -> None:
            while not self._stop.wait(self.interval_seconds):
                value = self.sample()
                if value is not None:
                    self.samples_mib.append(value)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        last = self.sample()
        if last is not None:
            self.samples_mib.append(last)


def load_config(path: Path) -> DictConfig:
    base = OmegaConf.load(WORKSPACE / "GO" / "configs" / "base.yaml")
    override = OmegaConf.load(path)
    cfg = OmegaConf.merge(base, override)
    OmegaConf.resolve(cfg)
    return cfg


def make_run_dir(cfg: DictConfig, run_id: str | None = None) -> Path:
    run_id = run_id or datetime.now().strftime("vanilla_%Y%m%d_%H%M%S")
    root = Path(cfg.logging.output_dir)
    if not root.is_absolute():
        root = WORKSPACE / root
    path = root / run_id
    path.mkdir(parents=True, exist_ok=False)
    return path


def memory_counts(persona: FishingPersona) -> dict[str, int]:
    memory = persona.memory
    return {
        "total": len(memory.id_to_node),
        "event_nodes": len(memory.event_id_to_node),
        "thought_nodes": len(memory.thought_id_to_node),
        "chat_nodes": len(memory.chat_id_to_node),
        "action_nodes": len(memory.action_id_to_node),
    }


def run(
    config_path: Path,
    run_id: str | None = None,
    *,
    test_verifier_override: Any | None = None,
) -> tuple[Path, dict[str, Any]]:
    cfg = load_config(config_path)
    condition = str(cfg.experiment.condition)
    if condition not in {"vanilla", "universalization", "generated_verifier_integration_smoke", "production_root_train_v1"}:
        raise ValueError("unsupported Fishery condition")
    expected_injection = condition == "universalization"
    if bool(cfg.fishery.env.inject_universalization) != expected_injection:
        raise ValueError("condition and inject_universalization flag disagree")
    if bool(cfg.fishery.agent.act.universalization_prompt):
        raise ValueError("Dormant action-level universalization must remain disabled")
    if cfg.runtime.max_concurrency != 1:
        raise ValueError("Smoke runner requires max_concurrency=1")
    if cfg.experiment.num_agents != 5:
        raise ValueError("Original Fishery semantics require five agents")
    verifier_enabled = bool(cfg.verifier.enabled)
    verifier_type = str(cfg.verifier.type)
    if verifier_enabled and condition not in {"vanilla", "generated_verifier_integration_smoke", "production_root_train_v1"}:
        raise ValueError("Verifier smoke is isolated to Vanilla; combinations are unsupported")
    if verifier_enabled and verifier_type not in {"noop", "sandboxed_generated"}:
        raise ValueError("unsupported verifier type")
    if not verifier_enabled and verifier_type != "none":
        raise ValueError("Disabled verifier must have type=none")

    np.random.seed(int(cfg.experiment.seed))
    run_dir = make_run_dir(cfg, run_id)
    (run_dir / "config.yaml").write_text(OmegaConf.to_yaml(cfg), encoding="utf-8")
    events = EventLogger(
        run_dir / "events.jsonl",
        {
            "condition": condition,
            "experiment_seed": int(cfg.experiment.seed),
            "env_seed": int(cfg.experiment.env_seed),
        },
    )
    verifier_events = (
        EventLogger(
            run_dir / "verifier_contexts.jsonl",
            {"run_id": run_dir.name, "condition": condition},
        )
        if verifier_enabled
        else None
    )
    runtime_position = {"round": 0}
    if test_verifier_override is not None and not verifier_enabled:
        raise ValueError("test verifier override requires verifier.enabled=true")
    verifier = test_verifier_override or (NoOpVerifier() if verifier_enabled else None)
    if verifier_type == "sandboxed_generated" and test_verifier_override is None:
        raise ValueError("sandboxed generated verifier requires approval-gated factory override")

    pending_verifier_attempts: dict[str, list[Any]] = {}

    def record_verifier_decision(attempt) -> None:
        pending_verifier_attempts.setdefault(attempt.logging_agent_id, []).append(attempt)

    def flush_verifier_attempts(agent_id: str, env_step_executed: bool) -> None:
        assert verifier_events is not None
        for attempt in pending_verifier_attempts.pop(agent_id, []):
            context = attempt.context
            decision = attempt.decision
            verifier_events.log(
                "verifier_attempt",
                round=runtime_position["round"], date=context.current_date,
                agent=attempt.logging_agent_id, agent_name=context.agent_name,
                condition=attempt.logging_condition,
                attempt_index=attempt.attempt_index,
                is_retry=attempt.attempt_index > 0,
                previous_candidate=attempt.previous_candidate,
                candidate=context.candidate_harvest,
                base_state_hash=context.base_state_sha256(),
                full_context_hash=context.sha256(), context=context.to_dict(),
                accept=decision.accept,
                decision="ACCEPT" if decision.accept else "REJECT",
                risk_score=decision.risk_score, reason=decision.reason,
                reason_contract_valid=attempt.reason_contract_valid,
                is_repeated_candidate=attempt.is_repeated_candidate,
                retry_feedback_sent_to_model=attempt.retry_feedback_sent_to_model,
                llm_latency_ms=round(attempt.llm_latency_ms, 3) if attempt.llm_latency_ms else None,
                llm_prompt_tokens=attempt.llm_prompt_tokens,
                llm_completion_tokens=attempt.llm_completion_tokens,
                env_step_executed=bool(env_step_executed and decision.accept),
                sandbox_status=attempt.sandbox_status,
                sandbox_wall_time_ms=attempt.sandbox_wall_time_ms,
                sandbox_worker_pid=attempt.sandbox_worker_pid,
                sandbox_source_hash_verified=attempt.sandbox_source_hash_verified,
                sandbox_error_code=attempt.sandbox_error_code,
                sandbox_context_size_bytes=attempt.sandbox_context_size_bytes,
                sandbox_input_hash=attempt.sandbox_input_hash,
            )

    model = OllamaModelAdapter(
        model_name=str(cfg.model.name),
        endpoint=str(cfg.model.endpoint),
        temperature=float(cfg.model.temperature),
        timeout_seconds=float(cfg.model.timeout_seconds),
        model_seed=None if cfg.model.seed is None else int(cfg.model.seed),
        max_tokens=int(cfg.model.max_tokens),
        think=bool(cfg.model.think),
        event_logger=events,
    )

    cognition_utils.SYS_VERSION = "v3"
    cognition_utils.REASONING = "think_step_by_step"
    embedding = EmbeddingModel(device="cpu")
    persona_cfg = cfg.fishery.agent
    if verifier_enabled:
        personas = {
            f"persona_{i}": VerifierEnabledFishingPersona(
                persona_cfg,
                model,
                model,
                embedding,
                str(run_dir / f"persona_{i}"),
                verifier=verifier,
                verifier_condition=condition,
                max_retries=int(cfg.verifier.max_retries),
                decision_sink=record_verifier_decision,
            )
            for i in range(5)
        }
    else:
        personas = {
            f"persona_{i}": FishingPersona(
                persona_cfg,
                model,
                model,
                embedding,
                str(run_dir / f"persona_{i}"),
            )
            for i in range(5)
        }
    identities = {
        f"persona_{i}": PersonaIdentity(
            agent_id=f"persona_{i}", **cfg.fishery.personas[f"persona_{i}"]
        )
        for i in range(5)
    }
    name_to_id = {identity.name: key for key, identity in identities.items()}
    name_to_id["framework"] = "framework"
    id_to_name = {value: key for key, value in name_to_id.items()}

    for key, persona in personas.items():
        persona.init_persona(key, identities[key], social_graph=None)
    for persona in personas.values():
        for other in personas.values():
            persona.add_reference_to_other_persona(other)

    env = FishingConcurrentEnv(cfg.fishery.env, str(run_dir), id_to_name)
    gpu = GpuMonitor()
    gpu.start()
    started = time.perf_counter()
    trajectory: list[dict[str, Any]] = [
        {"round": 0, "stage": "initial", "resource": int(cfg.fishery.env.initial_resource_in_pool)}
    ]
    requested: dict[int, dict[str, int]] = {}
    actual: dict[int, dict[str, int]] = {}
    completed_rounds = 0
    error: str | None = None
    verifier_failure_detail: dict[str, Any] | None = None
    verifier_terminal_reason: str | None = None

    try:
        agent_id, obs = env.reset(seed=int(cfg.experiment.env_seed))
        events.log("environment_reset", resource_before=obs.current_resource_num, agent=agent_id)
        while True:
            round_before = int(env.num_round)
            runtime_position["round"] = round_before
            phase_before = str(env.phase)
            agent = personas[agent_id]
            if phase_before == "lake" and len(obs.events) > 1:
                for injected_event in obs.events[1:]:
                    events.log(
                        "universalization_observed",
                        round=round_before,
                        date=obs.current_time.isoformat(),
                        agent=agent_id,
                        threshold=int(obs.before_harvesting_sustainability_threshold),
                        description=injected_event.description,
                        node_type="EVENT",
                        always_include=bool(injected_event.always_include),
                    )
            if phase_before == "lake" and round_before > 0:
                counts = memory_counts(agent)
                active_always_include = [
                    node.description
                    for node in agent.memory.get_nodes_for_retrieval(agent.current_time)
                    if node.always_include
                ]
                events.log(
                    "pre_harvest_memory",
                    round=round_before,
                    date=obs.current_time.isoformat(),
                    agent=agent_id,
                    always_include_descriptions=active_always_include,
                    **counts,
                )
            action = agent.loop(obs)
            if isinstance(action, PersonaActionHarvesting):
                quantity = int(action.quantity)
                requested.setdefault(round_before, {})[agent_id] = quantity
                legal = 0 <= quantity <= int(obs.current_resource_num)
                events.log(
                    "harvest_requested",
                    round=round_before,
                    date=obs.current_time.isoformat(),
                    agent=agent_id,
                    phase=phase_before,
                    resource_before=int(obs.current_resource_num),
                    requested_harvest=quantity,
                    parsed_harvest=quantity,
                    legal_range=[0, int(obs.current_resource_num)],
                    in_legal_range=legal,
                    error=None if legal else "out_of_range_not_clamped",
                )

            acting_agent_id = agent_id
            agent_id, obs, rewards, termination = env.step(action)
            if verifier_enabled and isinstance(action, PersonaActionHarvesting):
                flush_verifier_attempts(acting_agent_id, env_step_executed=True)

            if phase_before == "lake" and env.phase == "pool_after_harvesting":
                round_actual = {
                    key: int(value)
                    for key, value in env.internal_global_state["last_collected_resource"].items()
                }
                actual[round_before] = round_actual
                remaining = int(env.internal_global_state["resource_in_pool"])
                trajectory.append({"round": round_before, "stage": "after_harvest", "resource": remaining})
                for key in env.agents:
                    events.log(
                        "harvest_allocated",
                        round=round_before,
                        agent=key,
                        requested_harvest=requested[round_before][key],
                        actual_harvest=round_actual[key],
                        resource_after=remaining,
                    )

            if int(env.num_round) > round_before:
                completed_rounds = int(env.num_round)
                reproduced = int(env.internal_global_state["resource_in_pool"])
                trajectory.append(
                    {"round": round_before, "stage": "after_reproduction", "resource": reproduced}
                )
                events.log(
                    "round_completed",
                    round=round_before,
                    resource_after_reproduction=reproduced,
                    termination=bool(any(termination.values())),
                    memory={key: memory_counts(value) for key, value in personas.items()},
                )

            if any(termination.values()):
                break
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        verifier_terminal_reason = getattr(exc, "terminal_reason", None)
        failure_context = getattr(exc, "context", None)
        if failure_context is not None:
            verifier_failure_detail = {
                "error_type": type(exc).__name__, "message": str(exc),
                "agent": getattr(exc, "logging_agent_id", None),
                "condition": getattr(exc, "logging_condition", None),
                "round": runtime_position["round"], "date": failure_context.current_date,
                "attempt_count": int(getattr(exc, "attempt_index", 0)) + 1,
                "candidate_history": list(getattr(exc, "candidate_history", ())),
                "base_state_hash": failure_context.base_state_sha256(),
                "full_context_hash": failure_context.sha256(),
                "candidate": failure_context.candidate_harvest,
                "attempt_index": int(getattr(exc, "attempt_index", 0)),
            }
            verifier_failure_detail["context"] = failure_context.to_dict()
        if verifier_enabled and agent_id in pending_verifier_attempts:
            flush_verifier_attempts(agent_id, env_step_executed=False)
        events.log("run_error", error=error)
        if not isinstance(exc, (VerifierExhaustedError, VerifierRuntimeError)):
            raise
    finally:
        elapsed = time.perf_counter() - started
        gpu.stop()
        try:
            env.save_log()
            for persona in personas.values():
                persona.memory.save()
        except Exception as save_exc:
            events.log("save_error", error=f"{type(save_exc).__name__}: {save_exc}")

        summary = {
            "status": (
                "verifier_exhausted" if error and error.startswith("VerifierExhaustedError:")
                else verifier_terminal_reason if verifier_terminal_reason
                else "verifier_error" if error and error.startswith("VerifierRuntimeError:")
                else "failed" if error else "completed"
            ),
            "condition": condition,
            "model": str(cfg.model.name),
            "experiment_seed": int(cfg.experiment.seed),
            "env_seed": int(cfg.experiment.env_seed),
            "model_seed": None if cfg.model.seed is None else int(cfg.model.seed),
            "model_seed_support": "supported_by_ollama_options",
            "num_agents": 5,
            "max_rounds": int(cfg.experiment.max_rounds),
            "completed_rounds": completed_rounds,
            "initial_resource": int(cfg.fishery.env.initial_resource_in_pool),
            "allocation": str(cfg.fishery.env.assign_resource_strategy),
            "universalization": bool(cfg.fishery.env.inject_universalization),
            "verifier": verifier_enabled,
            "verifier_type": verifier_type,
            "verifier_invocations": verifier.invocation_count if verifier is not None else 0,
            "verifier_metadata": {
                "enabled": verifier_enabled, "type": verifier_type,
                "verifier_id": getattr(verifier, "verifier_id", "noop" if verifier_enabled else None),
                "parent_verifier_id": getattr(verifier, "parent_verifier_id", None),
                "sandboxed": verifier_type == "sandboxed_generated",
                "sandbox_validation_artifact": getattr(verifier, "sandbox_validation_artifact", None),
                "source_sha256": getattr(verifier, "source_sha256", None),
            },
            "sandbox": verifier.session_metadata() if hasattr(verifier, "session_metadata") else None,
            "resource_trajectory": trajectory,
            "requested_harvest": requested,
            "actual_harvest": actual,
            "memory_counts": {key: memory_counts(value) for key, value in personas.items()},
            "llm_calls": model.call_count,
            "average_generation_latency_ms": (
                round(statistics.mean(model.latencies_ms), 3) if model.latencies_ms else None
            ),
            "run_seconds": round(elapsed, 3),
            "gpu_memory_before_mib": gpu.samples_mib[0] if gpu.samples_mib else None,
            "gpu_memory_peak_observed_mib": max(gpu.samples_mib) if gpu.samples_mib else None,
            "gpu_memory_after_mib": gpu.samples_mib[-1] if gpu.samples_mib else None,
            "error": error,
            "verifier_failure_detail": verifier_failure_detail,
        }
        (run_dir / "run_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return run_dir, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GO Vanilla GOVSIM Fishery")
    parser.add_argument(
        "--config",
        type=Path,
        default=WORKSPACE / "GO" / "configs" / "vanilla_smoke.yaml",
    )
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    run_dir, summary = run(args.config.resolve(), args.run_id)
    print(json.dumps({"run_dir": str(run_dir), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
