from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from GO.adapters.pathfinder_compat import current_role
from GO.logging import EventLogger


@dataclass
class OllamaChain:
    model_name: str
    messages: list[dict[str, str]] = field(default_factory=list)
    values: dict[str, Any] = field(default_factory=dict)
    token_in: int = 0
    token_out: int = 0
    final_content: str = ""
    thinking: str = ""
    cursor: int = 0
    rendered: list[str] = field(default_factory=list)

    def __iadd__(self, text: Any):
        value = str(text)
        role = current_role()
        if self.messages and self.messages[-1]["role"] == role:
            self.messages[-1]["content"] += value
        else:
            self.messages.append({"role": role, "content": value})
        self.rendered.append(value)
        return self

    def __getitem__(self, name: str) -> Any:
        return self.values[name]

    def set(self, name: str, value: Any):
        self.values[name] = value
        return self

    @property
    def model_name(self) -> str:  # type: ignore[override]
        return self._model_name

    @model_name.setter
    def model_name(self, value: str) -> None:
        self._model_name = value

    def _current_prompt(self) -> str:
        return "\n".join(f"{m['role']}: {m['content']}" for m in self.messages)

    def html(self) -> str:
        body = self._current_prompt()
        if self.thinking:
            body += f"\nthinking: {self.thinking}"
        if self.final_content:
            body += f"\nassistant-final: {self.final_content}"
        return f"<pre>{html.escape(body)}</pre>"


class OllamaModelAdapter:
    """GOVSIM model surface backed by Ollama's non-streaming chat API."""

    def __init__(
        self,
        *,
        model_name: str,
        endpoint: str,
        temperature: float,
        timeout_seconds: float,
        model_seed: int | None,
        max_tokens: int = 1024,
        think: bool = True,
        event_logger: EventLogger | None = None,
    ) -> None:
        self.model_name = model_name
        self.endpoint = endpoint.rstrip("/")
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.model_seed = model_seed
        self.max_tokens = max_tokens
        self.think = think
        self.event_logger = event_logger
        self._agent = ""
        self._phase = ""
        self._query = ""
        self.latencies_ms: list[float] = []
        self.call_count = 0

    def start_chain(self, agent_name: str, phase_name: str, query_name: str) -> OllamaChain:
        self._agent = agent_name
        self._phase = phase_name
        self._query = query_name
        return OllamaChain(self.model_name)

    def end_chain(self, agent_name: str, lm: OllamaChain) -> None:
        if agent_name != self._agent:
            raise ValueError(f"chain agent mismatch: {agent_name} != {self._agent}")

    def _request(self, lm: OllamaChain, call_type: str, max_tokens: int | None = None) -> None:
        options: dict[str, Any] = {
            "temperature": self.temperature,
            "num_predict": min(max_tokens or self.max_tokens, self.max_tokens),
        }
        if self.model_seed is not None:
            options["seed"] = self.model_seed
        payload = {
            "model": self.model_name,
            "messages": lm.messages,
            "stream": False,
            "think": self.think,
            "options": options,
        }
        started = time.perf_counter()
        error = None
        response_data: dict[str, Any] = {}
        try:
            response = requests.post(
                f"{self.endpoint}/api/chat",
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            response_data = response.json()
            message = response_data.get("message") or {}
            lm.final_content = str(message.get("content") or "").strip()
            lm.thinking = str(message.get("thinking") or "").strip()
            lm.cursor = 0
            lm.token_in += int(response_data.get("prompt_eval_count") or 0)
            lm.token_out += int(response_data.get("eval_count") or 0)
            if not lm.final_content and response_data.get("done_reason") == "length":
                raise RuntimeError("Ollama exhausted num_predict in thinking before final content")
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            latency_ms = (time.perf_counter() - started) * 1000
            self.latencies_ms.append(latency_ms)
            self.call_count += 1
            if self.event_logger:
                self.event_logger.log(
                    "llm_call",
                    agent=self._agent,
                    phase=self._phase,
                    llm_call_type=call_type,
                    query=self._query,
                    model=self.model_name,
                    model_seed=self.model_seed,
                    temperature=self.temperature,
                    latency_ms=round(latency_ms, 3),
                    prompt_tokens=response_data.get("prompt_eval_count"),
                    completion_tokens=response_data.get("eval_count"),
                    done_reason=response_data.get("done_reason"),
                    final_content=lm.final_content,
                    thinking=lm.thinking,
                    error=error,
                )

    def _ensure_content(self, lm: OllamaChain, call_type: str, max_tokens: int | None = None) -> None:
        if not lm.final_content or lm.cursor >= len(lm.final_content):
            self._request(lm, call_type, max_tokens)

    def _consume(self, lm: OllamaChain, stop_regex: str | None, save_stop_text: bool) -> str:
        remaining = lm.final_content[lm.cursor :]
        if not stop_regex:
            lm.cursor = len(lm.final_content)
            return remaining.strip()
        match = re.search(stop_regex, remaining, flags=re.IGNORECASE | re.MULTILINE)
        if not match:
            lm.cursor = len(lm.final_content)
            return remaining.strip()
        end = match.end() if save_stop_text else match.start()
        value = remaining[:end].strip()
        lm.cursor += match.end()
        return value

    def gen(
        self,
        previous_lm: OllamaChain,
        name: str | None = None,
        default_value: str = "",
        *,
        max_tokens: int = 8000,
        stop_regex: str | None = None,
        save_stop_text: bool = False,
        temperature: float | None = None,
        top_p: float | None = None,
    ) -> OllamaChain:
        del temperature, top_p
        key = name or "generation"
        try:
            self._ensure_content(previous_lm, "gen", max_tokens)
            if key == "reasoning" and previous_lm.thinking:
                value = previous_lm.thinking
            else:
                value = self._consume(previous_lm, stop_regex, save_stop_text)
            previous_lm.values[key] = value if value else default_value
        except Exception as exc:
            previous_lm.values[key] = default_value
            if self.event_logger:
                self.event_logger.log("adapter_fallback", operation="gen", name=key, error=str(exc))
        return previous_lm

    def find(
        self,
        previous_lm: OllamaChain,
        name: str | None = None,
        default_value: str = "",
        *,
        max_tokens: int = 8000,
        regex: str | None = None,
        stop_regex: str | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
    ) -> OllamaChain:
        del stop_regex, temperature, top_p
        key = name or "match"
        try:
            self._ensure_content(previous_lm, "find", max_tokens)
            remaining = previous_lm.final_content[previous_lm.cursor :]
            match = re.search(regex or r".*", remaining, flags=re.MULTILINE)
            value = match.group(0) if match else default_value
            if match:
                previous_lm.cursor += match.end()
            previous_lm.values[key] = value
            if self.event_logger:
                self.event_logger.log(
                    "parsed_value",
                    agent=self._agent,
                    phase=self._phase,
                    query=self._query,
                    operation="find",
                    name=key,
                    regex=regex,
                    value=value,
                    source="final_content_only",
                )
        except Exception as exc:
            previous_lm.values[key] = default_value
            if self.event_logger:
                self.event_logger.log("adapter_fallback", operation="find", name=key, error=str(exc))
        return previous_lm

    def select(
        self,
        previous_lm: OllamaChain,
        options: list[str],
        default_value: str | None = None,
        name: str | None = None,
    ) -> OllamaChain:
        key = name or "selection"
        try:
            self._ensure_content(previous_lm, "select")
            remaining = previous_lm.final_content[previous_lm.cursor :]
            selected = None
            candidates = []
            for option in options:
                match = re.search(rf"(?<!\w){re.escape(option)}(?!\w)", remaining, re.IGNORECASE)
                if match:
                    candidates.append((match.start(), -len(option), match, option))
            if candidates:
                _, _, match, option = min(candidates, key=lambda item: (item[0], item[1]))
                selected = next((x for x in options if x.lower() == option.lower()), option)
                previous_lm.cursor += match.end()
            previous_lm.values[key] = selected if selected is not None else default_value
            if self.event_logger:
                self.event_logger.log(
                    "parsed_value",
                    agent=self._agent,
                    phase=self._phase,
                    query=self._query,
                    operation="select",
                    name=key,
                    value=previous_lm.values[key],
                    source="final_content_only",
                )
        except Exception as exc:
            previous_lm.values[key] = default_value
            if self.event_logger:
                self.event_logger.log("adapter_fallback", operation="select", name=key, error=str(exc))
        return previous_lm
