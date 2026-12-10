"""The JSON model port over a local Ollama server: schema-constrained, seeded, no thinking, retried, logged."""
import json

import httpx
import pytest

from agents.adapters.ollama import OllamaJsonModel
from agents.domain.errors import LlmUnavailable

SCHEMA = {"type": "object", "properties": {"letter": {"type": "string"}}, "required": ["letter"]}


def ok(content: str):
    return 200, {"model": "qwen3:8b", "message": {"role": "assistant", "content": content}, "done": True,
                 "prompt_eval_count": 120, "eval_count": 30}


def make(responses, **kw):
    seen, logs, sleeps = [], [], []
    queue = list(responses)

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        r = queue.pop(0)
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r[0], json=r[1])

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://ollama.test")
    model = OllamaJsonModel(http, model="qwen3:8b", log=logs.append, sleep=sleeps.append, label="voice", **kw)
    return model, seen, logs, sleeps


def test_the_request_carries_the_schema_a_fixed_seed_and_no_thinking():
    model, seen, _, _ = make([ok('{"letter": "Greetings."}')], temperature=0.2, seed=11)
    assert model.complete("sys", "user", SCHEMA) == {"letter": "Greetings."}
    path, body = seen[0]
    assert path == "/api/chat"
    assert body["model"] == "qwen3:8b" and body["stream"] is False and body["think"] is False
    assert body["format"] == SCHEMA
    assert body["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert body["options"]["seed"] == 11 and body["options"]["temperature"] == 0.2


def test_every_call_is_logged_with_its_tokens_and_time():
    model, _, logs, _ = make([ok('{"letter": "x"}')])
    model.complete("s", "u", SCHEMA)
    assert logs[0]["label"] == "voice" and logs[0]["model"] == "qwen3:8b" and logs[0]["ok"] is True
    assert logs[0]["in"] == 120 and logs[0]["out"] == 30 and "s" in logs[0]


def test_transport_errors_server_errors_and_broken_json_are_retried():
    model, seen, logs, sleeps = make([httpx.ConnectError("refused"), (500, {"error": "busy"}), ok("{broken"),
                                      ok('{"letter": "at last"}')], retries=3)
    assert model.complete("s", "u", SCHEMA) == {"letter": "at last"}
    assert len(seen) == 4 and len(sleeps) == 3 and [e["ok"] for e in logs] == [False, False, False, True]


def test_a_missing_model_is_not_retried():
    model, seen, _, _ = make([(404, {"error": "model 'qwen3:8b' not found"})], retries=3)
    with pytest.raises(LlmUnavailable, match="not found"):
        model.complete("s", "u", SCHEMA)
    assert len(seen) == 1


def test_it_gives_up_after_its_retries():
    model, seen, _, _ = make([(500, {"error": "busy"})] * 3, retries=2)
    with pytest.raises(LlmUnavailable):
        model.complete("s", "u", SCHEMA)
    assert len(seen) == 3
