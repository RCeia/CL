"""The one LLM shared by every question-answering system, plus the embedding model used by B1.

Talks to Ollama's native chat API when `qa.context_tokens` is set (the only way to choose Ollama's context window:
its OpenAI-compatible endpoint ignores num_ctx and silently cuts longer prompts to their last ~2k tokens), or to
any OpenAI-compatible server (vLLM, Ollama) when it is null. Temperature 0 and a fixed seed keep answers repeatable;
every call is counted and timed, because LLM calls and latency are reported metrics. A prompt that could exceed the
context window is refused instead of being sent and cut.
"""
import json
import os
import time
from typing import Any

import requests

from p0_commons.config import Settings

# Conservative: the prompts here measured 4.8 characters per qwen2.5 token, so 3.5 leaves a wide margin.
CHARS_PER_TOKEN = 3.5


class PromptTooLong(ValueError):
    pass


class QaLlm:
    def __init__(self, base_url: str, model: str, embedding_model: str, temperature: float, max_tokens: int, timeout: float,
                 context_tokens: int | None = None):
        self.base_url = base_url.rstrip("/")
        self.native_url = self.base_url.removesuffix("/v1") if context_tokens else None
        self.model = model
        self.embedding_model = embedding_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.context_tokens = context_tokens
        self.session = requests.Session()
        if os.environ.get("LLM_API_KEY"):
            self.session.headers["Authorization"] = f"Bearer {os.environ['LLM_API_KEY']}"
        self.calls = 0
        self.seconds = 0.0
        self.max_prompt_chars = 0

    @classmethod
    def from_settings(cls, settings: Settings) -> "QaLlm":
        qa = settings["qa"]
        return cls(
            base_url=settings.value("llm", "base_url", env="LLM_BASE_URL"),
            model=os.environ.get("QA_MODEL") or qa["model"],
            embedding_model=qa["embedding_model"],
            temperature=qa["temperature"],
            max_tokens=qa["max_tokens"],
            timeout=qa["timeout_seconds"],
            context_tokens=qa.get("context_tokens"),
        )

    def reset(self) -> None:
        self.calls, self.seconds, self.max_prompt_chars = 0, 0.0, 0

    def check_length(self, system: str, user: str) -> None:
        chars = len(system) + len(user)
        self.max_prompt_chars = max(self.max_prompt_chars, chars)
        limit = self.context_tokens or 4096  # Ollama's default window when none is set
        if chars / CHARS_PER_TOKEN + self.max_tokens > limit:
            raise PromptTooLong(f"prompt of {chars} characters may not fit a {limit}-token context window")

    def json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """One chat call whose reply must follow `schema`; returns the parsed object ({} if it cannot be parsed)."""
        self.check_length(system, user)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        started = time.perf_counter()
        if self.native_url:
            payload = {
                "model": self.model, "messages": messages, "stream": False, "format": schema,
                "options": {"temperature": self.temperature, "seed": 2026, "num_predict": self.max_tokens,
                            "num_ctx": self.context_tokens},
            }
            response = self.session.post(f"{self.native_url}/api/chat", json=payload, timeout=self.timeout)
        else:
            payload = {
                "model": self.model, "messages": messages, "temperature": self.temperature, "max_tokens": self.max_tokens,
                "seed": 2026,
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}},
            }
            response = self.session.post(f"{self.base_url}/chat/completions", json=payload, timeout=self.timeout)
        self.seconds += time.perf_counter() - started
        self.calls += 1
        response.raise_for_status()
        body = response.json()
        text = (body["message"]["content"] if self.native_url else body["choices"][0]["message"]["content"]) or ""
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.session.post(
            f"{self.base_url}/embeddings", json={"model": self.embedding_model, "input": texts}, timeout=self.timeout
        )
        response.raise_for_status()
        return [item["embedding"] for item in sorted(response.json()["data"], key=lambda item: item["index"])]
