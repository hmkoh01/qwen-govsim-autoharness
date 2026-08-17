"""Self-contained stdlib-only generated-verifier worker. Stdout is JSONL protocol only."""
from __future__ import annotations

import hashlib
import json
import math
import sys
import time

sys.stdin.reconfigure(encoding="utf-8", errors="strict")
sys.stdout.reconfigure(encoding="utf-8", errors="strict")

ALLOWED_IMPORTS = frozenset({"math", "re", "statistics"})
MAX_REASON_CHARS = 2000


def _restricted_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0 or name not in ALLOWED_IMPORTS:
        raise ImportError("module is not available in generated verifier sandbox")
    return __import__(name, globals, locals, fromlist, level)


SAFE_BUILTINS = {
    "abs": abs, "min": min, "max": max, "sum": sum, "len": len,
    "range": range, "enumerate": enumerate, "zip": zip, "all": all, "any": any,
    "round": round, "int": int, "float": float, "bool": bool, "str": str,
    "tuple": tuple, "list": list, "dict": dict, "set": set, "sorted": sorted,
    "isinstance": isinstance, "Exception": Exception, "ValueError": ValueError,
    "__import__": _restricted_import,
}


def _source_id(source):
    canonical = source.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


def _context_hash(context):
    value = json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _sanitize(exc):
    first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
    return (type(exc).__name__ + ": " + first)[:500]


def _validate_decision(value):
    if type(value) is not dict or set(value) != {"accept", "risk_score", "reason"}:
        raise ValueError("result must be an exact accept/risk_score/reason dict")
    if type(value["accept"]) is not bool:
        raise ValueError("accept must be exact bool")
    risk = value["risk_score"]
    if type(risk) not in (int, float) or isinstance(risk, bool) or not math.isfinite(float(risk)) or not 0 <= float(risk) <= 1:
        raise ValueError("risk_score must be finite and within [0,1]")
    reason = value["reason"]
    if type(reason) is not str or not reason.strip() or len(reason) > MAX_REASON_CHARS:
        raise ValueError("reason must be non-empty and at most 2000 characters")
    return {"accept": value["accept"], "risk_score": float(risk), "reason": reason}


def _send(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main():
    verify = None
    verifier_id = None
    for line in sys.stdin:
        try:
            request = json.loads(line)
            op = request.get("op")
            if op == "load":
                source, expected = request["source"], request["verifier_id"]
                actual = _source_id(source)
                if actual != expected:
                    _send({"status": "SOURCE_INTEGRITY_ERROR", "verifier_id": actual}); continue
                try:
                    code = compile(source, "<generated_verifier>", "exec")
                except Exception as exc:
                    _send({"status": "COMPILE_ERROR", "error": _sanitize(exc)}); continue
                namespace = {"__builtins__": SAFE_BUILTINS}
                try:
                    exec(code, namespace, namespace)
                    candidate = namespace.get("verify")
                    if not callable(candidate):
                        raise ValueError("callable verify is missing")
                except Exception as exc:
                    _send({"status": "LOAD_ERROR", "error": _sanitize(exc)}); continue
                verify, verifier_id = candidate, expected
                _send({"status": "loaded", "verifier_id": verifier_id})
            elif op == "verify":
                request_id, context = request["request_id"], request["context"]
                before = _context_hash(context); started = time.perf_counter()
                if verify is None:
                    _send({"status": "LOAD_ERROR", "request_id": request_id, "error": "verifier not loaded"}); continue
                try:
                    raw_decision = verify(context)
                except MemoryError as exc:
                    decision, status, error = None, "MEMORY_LIMIT", _sanitize(exc)
                except Exception as exc:
                    decision, status, error = None, "RUNTIME_EXCEPTION", _sanitize(exc)
                else:
                    try:
                        decision = _validate_decision(raw_decision)
                        status, error = "OK", None
                    except Exception as exc:
                        decision, status, error = None, "OUTPUT_CONTRACT_ERROR", _sanitize(exc)
                _send({"status": status, "request_id": request_id, "verifier_id": verifier_id,
                       "decision": decision, "error": error,
                       "wall_time_ms": round((time.perf_counter() - started) * 1000, 6),
                       "input_hash_before": before, "input_hash_after": _context_hash(context)})
            elif op == "close":
                _send({"status": "closed"}); return
            elif op == "crash":
                sys.exit(73)
            else:
                _send({"status": "PROTOCOL_ERROR", "error": "unknown operation"})
        except Exception as exc:
            _send({"status": "PROTOCOL_ERROR", "error": _sanitize(exc)})


if __name__ == "__main__":
    main()
