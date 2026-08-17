import requests


def test_qwen_direct_final_content():
    response = requests.post(
        "http://localhost:11434/api/chat",
        json={
            "model": "qwen3:8b",
            "messages": [{"role": "user", "content": "Return only the integer 7."}],
            "stream": False,
            "think": True,
            "options": {"temperature": 0, "seed": 123, "num_predict": 256},
        },
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    assert data["model"] == "qwen3:8b"
    assert data["message"]["content"].strip() == "7"
    assert isinstance(data["message"].get("thinking"), str)
    assert data["prompt_eval_count"] > 0
    assert data["eval_count"] > 0
