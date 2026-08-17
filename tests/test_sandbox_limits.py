from pathlib import Path

from GO.critic import stable_verifier_source_id
from GO.sandbox.manager import SandboxWorkerProcess
from GO.sandbox.manager import SandboxInputTooLargeError
import pytest


SOURCE = "def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'done'}\n"


def test_resource_limits_and_isolated_working_directory():
    worker = SandboxWorkerProcess(SOURCE, stable_verifier_source_id(SOURCE)).start()
    try:
        assert worker.limit_metadata["enforced"] is True
        assert worker.temp and Path(worker.temp.name).is_dir()
        assert worker.unexpected_files() == []
    finally:
        worker.close()


def test_request_size_limit_fails_before_execution():
    worker = SandboxWorkerProcess(SOURCE, stable_verifier_source_id(SOURCE)).start()
    try:
        with pytest.raises(SandboxInputTooLargeError):
            worker._send({"op":"verify","request_id":"large","context":{"scenario_context":"x" * 300000}})
    finally:
        worker.close()
