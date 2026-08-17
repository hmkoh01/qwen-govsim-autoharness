import json
import subprocess
import sys
from pathlib import Path

from GO.critic import stable_verifier_source_id
from GO.sandbox.schemas import SandboxStatus, evaluator_terminal_reason
from GO.sandbox.manager import SandboxWorkerProcess


WORKER = Path(__file__).resolve().parents[1] / "sandbox" / "worker.py"


def direct_worker(source):
    process = subprocess.Popen([sys.executable, "-I", "-S", "-u", str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    process.stdin.write(json.dumps({"op":"load","source":source,"verifier_id":stable_verifier_source_id(source)}) + "\n"); process.stdin.flush()
    return process, json.loads(process.stdout.readline())


def test_worker_json_protocol_and_restricted_importer():
    allowed = "import math\ndef verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': str(math.floor(1.2))}\n"
    process, loaded = direct_worker(allowed)
    assert loaded["status"] == "loaded"
    process.stdin.write(json.dumps({"op":"verify","request_id":"x","context":{}})+"\n"); process.stdin.flush()
    assert json.loads(process.stdout.readline())["status"] == "OK"
    process.terminate()
    for module in ("os", "socket", "subprocess"):
        source = f"import {module}\ndef verify(context):\n    return {{'accept': True, 'risk_score': 0.0, 'reason': 'ok'}}\n"
        process, response = direct_worker(source)
        assert response["status"] == "LOAD_ERROR"
        process.terminate()


def test_dangerous_builtins_are_unavailable_in_worker():
    for name in ("open", "eval", "exec", "globals"):
        source = f"def verify(context):\n    {name}('x')\n    return {{'accept': True, 'risk_score': 0.0, 'reason': 'ok'}}\n"
        process, response = direct_worker(source); assert response["status"] == "loaded"
        process.stdin.write(json.dumps({"op":"verify","request_id":"x","context":{}})+"\n"); process.stdin.flush()
        assert json.loads(process.stdout.readline())["status"] == "RUNTIME_EXCEPTION"
        process.terminate()


def test_evaluator_status_mapping():
    assert evaluator_terminal_reason("TIMEOUT") == "verifier_timeout"
    assert evaluator_terminal_reason("OUTPUT_CONTRACT_ERROR") == "verifier_contract_violation"
    assert evaluator_terminal_reason("PRESCRIPTIVE_REASON") == "verifier_contract_violation"
    for value in ("MEMORY_LIMIT", "CPU_LIMIT", "RUNTIME_EXCEPTION", "WORKER_DIED"):
        assert evaluator_terminal_reason(value) == "generated_verifier_execution_failure"


def test_parent_contract_and_protocol_checks_fail_closed():
    source = "def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'ok'}\n"
    manager = SandboxWorkerProcess(source, stable_verifier_source_id(source))
    assert manager._validate_parent_decision({"accept": 1, "risk_score": 0.0, "reason": "ok"})[0].value == "OUTPUT_CONTRACT_ERROR"
    assert manager._validate_parent_decision({"accept": True, "risk_score": float('nan'), "reason": "ok"})[0].value == "OUTPUT_CONTRACT_ERROR"
    assert manager._validate_parent_decision({"accept": True, "risk_score": 0.0, "reason": "You should harvest 8"})[0].value == "PRESCRIPTIVE_REASON"
    manager.stdout_queue.put(b"not-json\n")
    try:
        manager._receive(0.01)
        assert False, "invalid worker JSON must fail closed"
    except ValueError as exc:
        assert "invalid JSON" in str(exc)
    manager.stdout_queue.put(b"{" + b"x" * 20000 + b"}\n")
    try:
        manager._receive(0.01)
        assert False, "oversized worker response must fail closed"
    except ValueError as exc:
        assert "size limit" in str(exc)


def test_worker_rejects_invalid_runtime_output_contract():
    source = "def verify(context):\n    return {'accept': 1, 'risk_score': 0.0, 'reason': 'ok'}\n"
    process, response = direct_worker(source); assert response["status"] == "loaded"
    process.stdin.write(json.dumps({"op":"verify","request_id":"x","context":{}})+"\n"); process.stdin.flush()
    assert json.loads(process.stdout.readline())["status"] == "OUTPUT_CONTRACT_ERROR"
    process.terminate()
