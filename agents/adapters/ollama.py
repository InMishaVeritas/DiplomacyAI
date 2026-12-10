"""The JSON model port (agents.domain.language.JsonModel) over a local Ollama server's native chat API.

The native API rather than the OpenAI-compatible one: it takes a JSON schema in `format` (constrained decoding),
turns thinking off for models that have it, and takes a seed, which keeps games reproducible (ADR-002, decision 7).
"""
import json
import time
from typing import Callable

import httpx

from agents.domain.errors import LlmUnavailable


class OllamaJsonModel:
    def __init__(self, http: httpx.Client, model: str, temperature: float = 0.0, seed: int = 7, num_ctx: int = 4096,
                 retries: int = 2, timeout: float = 120.0, keep_alive: str = "30m",
                 log: Callable[[dict], None] = lambda _: None, sleep: Callable[[float], None] = time.sleep, label: str = ""):
        self.http, self.model = http, model
        self.options = {"temperature": temperature, "seed": seed, "num_ctx": num_ctx}
        self.retries, self.timeout, self.keep_alive = retries, timeout, keep_alive
        self.log, self.sleep, self.label = log, sleep, label

    def complete(self, system: str, user: str, schema: dict) -> dict:
        body = {"model": self.model, "stream": False, "think": False, "format": schema, "options": self.options,
                "keep_alive": self.keep_alive,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        error = ""
        for attempt in range(self.retries + 1):
            result, error, retryable = self._attempt(body)
            if result is not None:
                return result
            if not retryable:
                break
            if attempt < self.retries:
                self.sleep(min(2.0 ** attempt, 30.0))
        raise LlmUnavailable(f"{self.model}: {error}")

    def _attempt(self, body: dict):
        """One call: (result, error, retryable)."""
        t0 = time.monotonic()
        try:
            r = self.http.post("/api/chat", json=body, timeout=self.timeout)
        except httpx.HTTPError as e:
            return self._fail(t0, f"transport: {e}", True)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code != 200:
            return self._fail(t0, f"HTTP {r.status_code}: {str(data.get('error', r.text))[:300]}", r.status_code >= 500 or r.status_code == 429)
        content = (data.get("message") or {}).get("content") or ""
        try:
            result = json.loads(content)
        except ValueError:
            return self._fail(t0, f"not JSON: {content[:200]}", True, data)
        self._log(t0, True, None, data)
        return result, None, False

    def _fail(self, t0: float, error: str, retryable: bool, data: dict | None = None):
        self._log(t0, False, error, data or {})
        return None, error, retryable

    def _log(self, t0: float, ok: bool, error: str | None, data: dict) -> None:
        self.log({"at": round(time.time(), 2), "label": self.label, "model": self.model, "s": round(time.monotonic() - t0, 2),
                  "in": data.get("prompt_eval_count"), "out": data.get("eval_count"), "ok": ok, "error": error})
