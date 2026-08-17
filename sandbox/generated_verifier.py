from __future__ import annotations

from pathlib import Path

from GO.runtime.verifier_types import VerifierContextV2, VerifierDecision

from .manager import SandboxWorkerProcess
from .schemas import evaluator_terminal_reason


class SandboxVerifierRuntimeError(RuntimeError):
    def __init__(self, result):
        super().__init__(f"sandbox generated verifier failed: {result.status}")
        self.result = result
        self.terminal_reason = evaluator_terminal_reason(result.status) or "generated_verifier_execution_failure"


class SandboxedGeneratedVerifier:
    def __init__(self, source: str, verifier_id: str, *, config_path: Path | None = None):
        self.verifier_id = verifier_id
        self.worker = SandboxWorkerProcess(source, verifier_id, config_path=config_path)
        self.last_result = None
        self.invocation_count = 0
        self._results = []
        self.close_status = "not_closed"

    def start(self): self.worker.start(); return self

    def execute(self, context: VerifierContextV2, **kwargs):
        self.invocation_count += 1
        self.last_result = self.worker.verify(context.to_dict(), **kwargs)
        self._results.append(self.last_result)
        return self.last_result

    def verify(self, context: VerifierContextV2) -> VerifierDecision:
        result = self.execute(context)
        if result.status != "OK": raise SandboxVerifierRuntimeError(result)
        return VerifierDecision(**result.decision)

    def close(self):
        self.worker.close(); self.close_status = "closed"
    def __enter__(self): return self.start()
    def __exit__(self, *_): self.close()

    def session_metadata(self):
        results = self._results
        return {
            "verifier_id": self.verifier_id, "worker_start_count": int(self.worker.process is not None),
            "source_load_count": self.worker.source_execution_count,
            "worker_pid": self.worker.process.pid if self.worker.process else None,
            "startup_ms": self.worker.startup_latency_ms, "load_ms": self.worker.load_latency_ms,
            "verify_calls": self.invocation_count,
            "ok_count": sum(x.status == "OK" for x in results),
            "timeout_count": sum(x.status == "TIMEOUT" for x in results),
            "contract_failure_count": sum(x.status in {"OUTPUT_CONTRACT_ERROR", "PRESCRIPTIVE_REASON"} for x in results),
            "execution_failure_count": sum(x.status in {"MEMORY_LIMIT", "CPU_LIMIT", "RUNTIME_EXCEPTION", "WORKER_DIED"} for x in results),
            "total_verify_wall_ms": sum(float(x.wall_time_ms or 0) for x in results),
            "close_status": self.close_status,
        }
