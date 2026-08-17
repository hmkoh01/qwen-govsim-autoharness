from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from GO.runners.run_fishery import WORKSPACE


def run_probe(output_dir: Path | None = None) -> dict:
    output_dir = output_dir or WORKSPACE / "GO" / "outputs" / "ollama_deterministic_probe"
    output_dir.mkdir(parents=True, exist_ok=True)
    prompt = "Return exactly this text and nothing else: GOVSIM-DETERMINISM-7"
    results = []
    for index in range(3):
        started = time.perf_counter()
        response = requests.post(
            "http://localhost:11434/api/chat",
            json={
                "model": "qwen3:8b",
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "seed": 0, "num_predict": 64},
            },
            timeout=120,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        response.raise_for_status()
        data = response.json()
        final_text = str((data.get("message") or {}).get("content") or "")
        results.append(
            {
                "index": index,
                "final_text": final_text,
                "response_sha256": hashlib.sha256(final_text.encode("utf-8")).hexdigest(),
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count"),
                "done_reason": data.get("done_reason"),
                "latency_ms": round(latency_ms, 3),
            }
        )
    hashes = {result["response_sha256"] for result in results}
    artifact = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": "qwen3:8b",
        "prompt": prompt,
        "temperature": 0,
        "seed": 0,
        "think": False,
        "runs": results,
        "deterministic_in_current_environment": len(hashes) == 1,
    }
    (output_dir / "probe.json").write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return artifact


if __name__ == "__main__":
    print(json.dumps(run_probe(), ensure_ascii=False, indent=2))
