"""The model client: OpenAI-style chat with tools over OpenRouter, pinned provider, retries, cost log, budget."""
import json

import httpx
import pytest

from agents.adapters.openrouter import OpenRouterLlm
from agents.domain.budget import BudgetExceeded, CostMeter
from agents.domain.toolloop import ToolCall
from agents.ports import LlmUnavailable

OK = {"model": "deepseek/deepseek-v3.2", "provider": "Featherless",
      "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Hello"}}],
      "usage": {"prompt_tokens": 10, "completion_tokens": 3, "cost": 0.001}}
TOOLS = {"model": "m", "choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "tool_calls": [
    {"id": "t1", "type": "function", "function": {"name": "check_orders", "arguments": '{"orders": ["A ROM H"]}'}},
    {"id": "t2", "type": "function", "function": {"name": "x", "arguments": "{broken"}}]}}], "usage": {"cost": 0.0}}


def make(responses, meter=None, **kw):
    seen, logs, sleeps = [], [], []
    queue = list(responses)

    def handler(request):
        seen.append(json.loads(request.content))
        r = queue.pop(0)
        if isinstance(r, Exception):
            raise r
        status, body, headers = r if len(r) == 3 else (*r, {})
        return httpx.Response(status, json=body, headers=headers)

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://openrouter.test/api/v1")
    llm = OpenRouterLlm(http, model="deepseek/deepseek-v3.2", provider="featherless/fp8", meter=meter or CostMeter(None),
                        log=logs.append, sleep=sleeps.append, label="ITALY", **kw)
    return llm, seen, logs, sleeps


def test_request_pins_model_and_provider_and_sends_tools():
    llm, seen, _, _ = make([(200, OK)], max_tokens=4000, reasoning=False)
    spec = [{"type": "function", "function": {"name": "f", "description": "", "parameters": {}}}]
    reply = llm.chat([{"role": "user", "content": "hi"}], spec)
    assert reply.text == "Hello" and reply.tool_calls == []
    body = seen[0]
    assert body["model"] == "deepseek/deepseek-v3.2" and body["max_tokens"] == 4000
    assert body["provider"] == {"order": ["featherless/fp8"], "allow_fallbacks": False}
    assert body["reasoning"] == {"enabled": False} and body["tools"] == spec and body["usage"] == {"include": True}


def test_no_tools_means_no_tools_field():
    llm, seen, _, _ = make([(200, OK)])
    llm.chat([], [])
    assert "tools" not in seen[0]


def test_tool_calls_are_parsed_and_bad_arguments_kept_as_text():
    llm, _, _, _ = make([(200, TOOLS)])
    assert llm.chat([], []).tool_calls == [ToolCall("t1", "check_orders", {"orders": ["A ROM H"]}), ToolCall("t2", "x", "{broken")]


def test_rate_limits_and_server_errors_are_retried_with_backoff():
    llm, seen, logs, sleeps = make([(429, {"error": {"message": "rate"}}, {"retry-after": "7"}), (502, {}),
                                    httpx.ConnectError("down"), (200, {"choices": []}), (200, OK)])
    assert llm.chat([], []).text == "Hello"
    assert len(seen) == 5 and sleeps == [7.0, 2.0, 4.0, 8.0]
    assert [entry["ok"] for entry in logs] == [False, False, False, False, True]


def test_giving_up_after_the_last_retry():
    llm, _, _, _ = make([(429, {})] * 3, retries=2)
    with pytest.raises(LlmUnavailable):
        llm.chat([], [])


def test_a_bad_request_is_not_retried():
    llm, seen, _, _ = make([(400, {"error": {"message": "bad"}})])
    with pytest.raises(LlmUnavailable):
        llm.chat([], [])
    assert len(seen) == 1


def test_an_error_inside_a_200_is_retried():
    llm, seen, _, _ = make([(200, {"error": {"message": "provider error", "code": 502}}), (200, OK)])
    assert llm.chat([], []).text == "Hello" and len(seen) == 2


def test_cost_is_logged_and_counted():
    meter = CostMeter(None)
    llm, _, logs, _ = make([(200, OK)], meter=meter)
    llm.chat([], [])
    entry = logs[0]
    assert (entry["label"], entry["usd"], entry["in"], entry["out"], entry["provider"], entry["finish"]) == \
        ("ITALY", 0.001, 10, 3, "Featherless", "stop")
    assert meter.spent == pytest.approx(0.001)


def test_budget_cap_stops_before_and_after_a_call():
    meter = CostMeter(0.0005)
    llm, seen, _, _ = make([(200, OK), (200, OK)], meter=meter)
    with pytest.raises(BudgetExceeded):
        llm.chat([], [])
    with pytest.raises(BudgetExceeded):
        llm.chat([], [])
    assert len(seen) == 1


def test_out_of_credit_is_retried_then_stops_the_run():
    """Found in the step 5 run: 402s became ordinary failures, so a game played on with every seat defaulted."""
    from agents.domain.budget import OutOfCredit
    no_credit = (402, {"error": {"message": "This request would exceed your available credits", "code": 402}})
    llm, seen, _, sleeps = make([no_credit, (200, OK)])
    assert llm.chat([], []).text == "Hello" and sleeps == [1.0]          # in-flight limit: settles, retried
    llm, seen, _, _ = make([no_credit] * 3, retries=2)
    with pytest.raises(OutOfCredit):
        llm.chat([], [])
    assert issubclass(OutOfCredit, BudgetExceeded)                        # the runner stops every seat for it
