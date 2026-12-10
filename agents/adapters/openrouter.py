"""The model port over OpenRouter's OpenAI-compatible chat API: one model, one provider, no silent fallback.

Retries rate limits and server errors with backoff, logs every attempt with its cost, and stops at the budget cap.
"""
import json
import time
from typing import Callable

import httpx

from agents.domain.budget import CostMeter, OutOfCredit
from agents.domain.errors import LlmUnavailable
from agents.domain.toolloop import Reply, ToolCall


class OpenRouterLlm:
    def __init__(self, http: httpx.Client, model: str, provider: str | None, meter: CostMeter,
                 log: Callable[[dict], None] = lambda _: None, sleep: Callable[[float], None] = time.sleep,
                 label: str = "", max_tokens: int = 4000, reasoning: bool | None = None, temperature: float | None = 0.0,
                 retries: int = 5, max_backoff: float = 60.0):
        self.http, self.model, self.provider, self.meter = http, model, provider, meter
        self.log, self.sleep, self.label = log, sleep, label
        self.max_tokens, self.reasoning, self.temperature = max_tokens, reasoning, temperature
        self.retries, self.max_backoff = retries, max_backoff

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply:
        self.meter.check()
        body = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, "usage": {"include": True}}
        if tools:
            body["tools"] = tools
        if self.provider:
            body["provider"] = {"order": [self.provider], "allow_fallbacks": False}
        if self.reasoning is not None:
            body["reasoning"] = {"enabled": self.reasoning}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        last_error, last_status = "", None
        for attempt in range(self.retries + 1):
            t0 = time.monotonic()
            reply, error, retry_after, retryable = self._attempt(body, t0)
            if reply is not None:
                return reply
            last_error, last_status = error, error.split(":")[0]
            if not retryable:
                break
            if attempt < self.retries:
                self.sleep(retry_after if retry_after is not None else min(2.0 ** attempt, self.max_backoff))
        if last_status == "HTTP 402":
            raise OutOfCredit(f"{self.model}: {last_error}")
        raise LlmUnavailable(f"{self.model}: {last_error}")

    def _attempt(self, body: dict, t0: float):
        """One call. Returns (reply, error, retry_after, retryable)."""
        try:
            r = self.http.post("/chat/completions", json=body, timeout=180)
        except httpx.HTTPError as e:
            self._log(t0, status=None, ok=False, error=f"transport: {e}")
            return None, f"transport: {e}", None, True
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code != 200:
            retryable = r.status_code in (402, 429) or r.status_code >= 500     # 402 may be in-flight credit
            error = f"HTTP {r.status_code}: {str(data.get('error', ''))[:300]}"
            self._log(t0, status=r.status_code, ok=False, error=error)
            return None, error, _retry_after(r), retryable
        usage = data.get("usage") or {}
        cost = float(usage.get("cost") or 0.0)
        choice = (data.get("choices") or [None])[0]
        message = (choice or {}).get("message") or {}
        calls = [_tool_call(c) for c in message.get("tool_calls") or []]
        ok = "error" not in data and choice is not None and bool(message.get("content") or calls)
        self._log(t0, status=200, ok=ok, usage=usage, cost=cost, data=data, choice=choice,
                  error=None if ok else str(data.get("error") or "empty response")[:300])
        self.meter.add(cost)
        if not ok:
            return None, str(data.get("error") or "empty response"), None, True
        return Reply(text=message.get("content") or "", tool_calls=calls), None, None, False

    def _log(self, t0, status, ok, error=None, usage=None, cost=0.0, data=None, choice=None):
        usage = usage or {}
        self.log({"at": round(time.time(), 2), "label": self.label, "s": round(time.monotonic() - t0, 2), "status": status,
                  "in": usage.get("prompt_tokens"), "out": usage.get("completion_tokens"), "usd": cost,
                  "provider": (data or {}).get("provider"), "served": (data or {}).get("model"),
                  "finish": (choice or {}).get("finish_reason"), "ok": ok, "error": error})


def _retry_after(r: httpx.Response) -> float | None:
    try:
        return float(r.headers["retry-after"])
    except (KeyError, ValueError):
        return None


def _tool_call(c: dict) -> ToolCall:
    raw = (c.get("function") or {}).get("arguments") or "{}"
    try:
        args = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        args = raw
    return ToolCall(c.get("id", ""), (c.get("function") or {}).get("name", ""), args if isinstance(args, dict) else raw)
