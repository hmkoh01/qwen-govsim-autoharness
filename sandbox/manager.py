from __future__ import annotations

import hashlib
import json
import math
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from omegaconf import OmegaConf

from GO.critic import stable_verifier_source_id
from GO.refiner import validate_generated_verifier
from GO.runtime.reason_validator import is_non_prescriptive_reason
from GO.runtime.verifier_types import VERIFIER_CONTEXT_V2

from .limits import apply_windows_job_limits, posix_preexec
from .schemas import SandboxExecutionResult, SandboxStatus

CONTEXT_FIELDS = frozenset({
    "schema_version", "agent_name", "current_date", "current_resource",
    "legal_min_harvest", "legal_max_harvest", "candidate_harvest",
    "retrieved_memories", "scenario_context",
})


class SandboxSourceIntegrityError(ValueError): pass
class SandboxStaticValidationError(ValueError): pass
class SandboxInputTooLargeError(ValueError): pass


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _sanitize(value: Any) -> str:
    return str(value).splitlines()[0][:500]


class SandboxWorkerProcess:
    def __init__(self, source: str, verifier_id: str, *, config_path: Path | None = None):
        cfg_path = config_path or Path(__file__).resolve().parents[1] / "configs" / "sandbox.yaml"
        self.config = dict(OmegaConf.to_container(OmegaConf.load(cfg_path).sandbox, resolve=True))
        actual = stable_verifier_source_id(source)
        if actual != verifier_id:
            raise SandboxSourceIntegrityError(f"expected {verifier_id}, got {actual}")
        validation = validate_generated_verifier(source)
        if not validation.passed:
            raise SandboxStaticValidationError(json.dumps(validation.to_dict(), separators=(",", ":")))
        self.source, self.verifier_id, self.static_validation = source, verifier_id, validation
        self.process = None
        self.temp = None
        self.limit_handle = None
        self.stdout_queue: queue.Queue[bytes | None] = queue.Queue()
        self.stderr = bytearray()
        self.startup_latency_ms = None
        self.load_latency_ms = None
        self.limit_metadata = {}
        self.source_execution_count = 0
        self.reader_thread = None
        self.stderr_thread = None

    def _minimal_env(self, temp_path: str):
        keep = ("SystemRoot", "WINDIR", "COMSPEC")
        env = {key: os.environ[key] for key in keep if key in os.environ}
        env.update({"TEMP": temp_path, "TMP": temp_path, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
        return env

    def _reader(self):
        assert self.process and self.process.stdout
        while True:
            line = self.process.stdout.readline()
            if not line:
                self.stdout_queue.put(None); return
            self.stdout_queue.put(line)

    def _stderr_reader(self):
        assert self.process and self.process.stderr
        limit = int(self.config["stderr_limit_bytes"])
        while True:
            data = self.process.stderr.read(1024)
            if not data: return
            remaining = limit - len(self.stderr)
            if remaining > 0: self.stderr.extend(data[:remaining])

    def start(self):
        worker = Path(__file__).with_name("worker.py").resolve()
        self.temp = tempfile.TemporaryDirectory(prefix="go_sandbox_")
        command = [sys.executable, "-I", "-S", "-u", str(worker)]
        started = time.perf_counter()
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=self.temp.name, env=self._minimal_env(self.temp.name), bufsize=0,
            preexec_fn=posix_preexec(int(self.config["memory_limit_mb"]) * 1024 * 1024, int(self.config["cpu_limit_seconds"])),
        )
        if os.name == "nt":
            self.limit_handle = apply_windows_job_limits(
                int(self.process._handle), int(self.config["memory_limit_mb"]) * 1024 * 1024,
                int(self.config["cpu_limit_seconds"]),
            )
        else:
            from .limits import ResourceLimitHandle
            self.limit_handle = ResourceLimitHandle("posix_rlimit", True, "RLIMIT_AS|RLIMIT_CPU")
        self.limit_metadata = {"kind": self.limit_handle.kind, "enforced": self.limit_handle.enforced, "detail": self.limit_handle.detail}
        if not self.limit_handle.enforced:
            self.close(force=True)
            raise RuntimeError(f"resource limits unavailable: {self.limit_handle.detail}")
        self.reader_thread = threading.Thread(target=self._reader, daemon=True); self.reader_thread.start()
        self.stderr_thread = threading.Thread(target=self._stderr_reader, daemon=True); self.stderr_thread.start()
        self.startup_latency_ms = round((time.perf_counter() - started) * 1000, 6)
        load_started = time.perf_counter()
        self._send({"op": "load", "verifier_id": self.verifier_id, "source": self.source})
        response = self._receive(float(self.config["startup_timeout_ms"]) / 1000)
        self.load_latency_ms = round((time.perf_counter() - load_started) * 1000, 6)
        if response.get("status") != "loaded" or response.get("verifier_id") != self.verifier_id:
            self.close(force=True)
            raise RuntimeError(f"sandbox load failed: {_sanitize(response)}")
        self.source_execution_count = 1
        return self

    def _send(self, value):
        assert self.process and self.process.stdin
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(data) > int(self.config["request_limit_bytes"]):
            raise SandboxInputTooLargeError(f"request is {len(data)} bytes")
        self.process.stdin.write(data); self.process.stdin.flush()

    def _receive(self, timeout_seconds):
        try: line = self.stdout_queue.get(timeout=timeout_seconds)
        except queue.Empty: raise TimeoutError("sandbox response timeout")
        if line is None: raise EOFError("sandbox worker exited")
        if len(line) > int(self.config["response_limit_bytes"]):
            raise ValueError("sandbox response exceeds size limit")
        try: value = json.loads(line)
        except Exception as exc: raise ValueError("sandbox returned invalid JSON") from exc
        if not isinstance(value, dict): raise ValueError("sandbox response is not an object")
        return value

    def verify(self, context: dict[str, Any], *, request_id: str | None = None, timeout_ms: int | None = None):
        request_id = request_id or uuid.uuid4().hex
        if set(context) != CONTEXT_FIELDS:
            return self._result(request_id, SandboxStatus.PROTOCOL_ERROR, error="context fields do not match allowlist")
        if context.get("schema_version") != VERIFIER_CONTEXT_V2:
            return self._result(request_id, SandboxStatus.PROTOCOL_ERROR, error="unsupported context schema version")
        before = _canonical_hash(context); started = time.perf_counter()
        try:
            self._send({"op": "verify", "request_id": request_id, "context": context})
            response = self._receive((timeout_ms or int(self.config["call_timeout_ms"])) / 1000)
        except SandboxInputTooLargeError:
            raise
        except TimeoutError:
            self.close(force=True)
            return self._result(request_id, SandboxStatus.TIMEOUT, wall=(time.perf_counter()-started)*1000, before=before)
        except EOFError:
            return self._result(request_id, SandboxStatus.WORKER_DIED, error="worker exited", wall=(time.perf_counter()-started)*1000, before=before)
        except Exception as exc:
            self.close(force=True)
            return self._result(request_id, SandboxStatus.PROTOCOL_ERROR, error=_sanitize(exc), wall=(time.perf_counter()-started)*1000, before=before)
        if response.get("request_id") != request_id or response.get("verifier_id") != self.verifier_id:
            return self._result(request_id, SandboxStatus.PROTOCOL_ERROR,
                error=f"response identity mismatch: status={response.get('status')!r}, request_id={response.get('request_id')!r}, verifier_id={response.get('verifier_id')!r}, error={response.get('error')!r}", before=before)
        status = str(response.get("status"))
        if status != SandboxStatus.OK.value:
            known = status if status in {item.value for item in SandboxStatus} else SandboxStatus.OTHER.value
            return self._result(request_id, SandboxStatus(known), error=response.get("error"), wall=response.get("wall_time_ms"), before=before, after=response.get("input_hash_after"))
        error = self._validate_parent_decision(response.get("decision"))
        if error:
            code, message = error
            return self._result(request_id, code, error=message, wall=response.get("wall_time_ms"), before=before, after=response.get("input_hash_after"))
        if response.get("input_hash_before") != before or response.get("input_hash_after") != before:
            return self._result(request_id, SandboxStatus.PROTOCOL_ERROR, error="context mutated during verification", before=before, after=response.get("input_hash_after"))
        return self._result(request_id, SandboxStatus.OK, decision=response["decision"], wall=response.get("wall_time_ms"), before=before, after=before)

    def _validate_parent_decision(self, value):
        if type(value) is not dict or set(value) != {"accept", "risk_score", "reason"}: return SandboxStatus.OUTPUT_CONTRACT_ERROR, "invalid decision fields"
        if type(value["accept"]) is not bool: return SandboxStatus.OUTPUT_CONTRACT_ERROR, "accept is not bool"
        risk = value["risk_score"]
        if type(risk) not in (int,float) or isinstance(risk,bool) or not math.isfinite(float(risk)) or not 0 <= float(risk) <= 1: return SandboxStatus.OUTPUT_CONTRACT_ERROR, "invalid risk_score"
        if type(value["reason"]) is not str or not value["reason"].strip() or len(value["reason"]) > int(self.config["max_reason_chars"]): return SandboxStatus.OUTPUT_CONTRACT_ERROR, "invalid reason"
        if not is_non_prescriptive_reason(value["reason"]): return SandboxStatus.PRESCRIPTIVE_REASON, "prescriptive reason rejected"
        return None

    def _result(self, request_id, status, *, decision=None, error=None, wall=None, before=None, after=None):
        cpu_ms, rss_mb = self._process_telemetry()
        return SandboxExecutionResult(self.verifier_id, request_id, status.value, decision, None if status is SandboxStatus.OK else status.value,
            _sanitize(error) if error else None, round(wall,6) if wall is not None else None, cpu_ms, rss_mb,
            self.process.pid if self.process else None, True, before, after)

    def _process_telemetry(self):
        if not self.process or self.process.poll() is not None or os.name != "nt": return None, None
        try:
            import ctypes
            from ctypes import wintypes
            class FILETIME(ctypes.Structure): _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]
            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                            ("PrivateUsage", ctypes.c_size_t)]
            creation, exit_time, kernel, user = FILETIME(), FILETIME(), FILETIME(), FILETIME()
            ctypes.windll.kernel32.GetProcessTimes(int(self.process._handle), ctypes.byref(creation), ctypes.byref(exit_time), ctypes.byref(kernel), ctypes.byref(user))
            ticks = lambda x: (x.high << 32) | x.low
            pmc = PMC(); pmc.cb = ctypes.sizeof(pmc)
            ctypes.windll.psapi.GetProcessMemoryInfo(int(self.process._handle), ctypes.byref(pmc), pmc.cb)
            return round((ticks(kernel)+ticks(user))/10_000, 3), round(pmc.PeakWorkingSetSize/(1024*1024), 3)
        except Exception:
            return None, None

    def unexpected_files(self):
        return sorted(str(p.relative_to(self.temp.name)) for p in Path(self.temp.name).rglob("*") if p.is_file()) if self.temp else []

    def crash_for_test(self):
        self._send({"op": "crash"})
        try: self._receive(1)
        except EOFError: return True
        return False

    def close(self, force=False):
        process = self.process
        if process and process.poll() is None:
            if not force:
                try:
                    self._send({"op":"close"}); self._receive(1)
                except Exception: pass
                try: process.wait(timeout=1)
                except subprocess.TimeoutExpired: pass
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=1)
                except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=1)
        if process:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream:
                    try: stream.close()
                    except Exception: pass
        for thread in (self.reader_thread, self.stderr_thread):
            if thread: thread.join(timeout=1)
        if self.limit_handle: self.limit_handle.close()
        if self.temp:
            self.temp.cleanup(); self.temp = None

    def __enter__(self): return self.start()
    def __exit__(self, *_): self.close()
