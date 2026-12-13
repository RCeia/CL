"""The one LLM shared by every question-answering system, plus the embedding model used by B1.

Talks to any OpenAI-compatible server (Ollama or vLLM). Temperature 0 and a fixed seed keep answers repeatable;
every call is counted and timed, because LLM calls and latency are reported metrics.
"""
import json
import os
import time
from typing import Any

import requests

from p0_commons.config import Settings


class QaLlm:
    def __init__(self, base_url: str, model: str, embedding_model: str, temperature: float, max_tokens: int, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embedding_model = embedding_model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.session = requests.Session()
        if os.environ.get("LLM_API_KEY"):
            self.session.headers["Authorization"] = f"Bearer {os.environ['LLM_API_KEY']}"
        self.calls = 0
        self.seconds = 0.0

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
        )

    def reset(self) -> None:
        self.calls, self.seconds = 0, 0.0

    def json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """One chat call whose reply must follow `schema`; returns the parsed object ({} if it cannot be parsed)."""
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "seed": 2026,
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}},
        }
        started = time.perf_counter()
        response = self.session.post(f"{self.base_url}/chat/completions", json=payload, timeout=self.timeout)
        self.seconds += time.perf_counter() - started
        self.calls += 1
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"] or ""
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
