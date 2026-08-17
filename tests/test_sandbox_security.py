from GO.critic import stable_verifier_source_id
from GO.sandbox.manager import SandboxWorkerProcess


CTX = {"schema_version":"verifier-context-v2","agent_name":"A","current_date":"2024-01-01","current_resource":100,"legal_min_harvest":0,"legal_max_harvest":100,"candidate_harvest":10,"retrieved_memories":[],"scenario_context":"x"}


def run(source, timeout=250):
    worker = SandboxWorkerProcess(source, stable_verifier_source_id(source)).start()
    result = worker.verify(CTX, timeout_ms=timeout)
    return worker, result


def test_timeout_terminates_worker_and_clean_worker_recovers():
    source = "def verify(context):\n    total = 0\n    for i in range(10 ** 9):\n        total += i\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n"
    worker, result = run(source, 100)
    assert result.status == "TIMEOUT" and worker.process.poll() is not None
    worker.close()
    clean = "def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n"
    recovered, result = run(clean)
    assert result.status == "OK"
    recovered.close()


def test_memory_attack_does_not_harm_parent():
    source = "def verify(context):\n    x = [0] * 100000000\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n"
    worker, result = run(source, 1000)
    assert result.status in {"MEMORY_LIMIT", "WORKER_DIED"}
    worker.close()


def test_worker_crash_isolated_and_recoverable():
    source = "def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n"
    worker = SandboxWorkerProcess(source, stable_verifier_source_id(source)).start()
    assert worker.crash_for_test() and worker.process.wait(timeout=1) == 73
    worker.close()
    recovered, result = run(source)
    assert result.status == "OK"
    recovered.close()
