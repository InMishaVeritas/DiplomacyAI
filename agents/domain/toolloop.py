"""A model that uses tools: send the transcript, run the tools it calls, return their results, until it answers.

Generic: the tools and what they mean come from the caller.
"""
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict | str        # a str when the model sent arguments that are not valid JSON


@dataclass(frozen=True)
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class Llm(Protocol):
    def chat(self, messages: list[dict], tools: list[dict]) -> Reply: ...


class ToolFailed(Exception):
    """Raised by a tool to tell the model why its call failed (the payload is sent back as is)."""

    def __init__(self, payload):
        super().__init__(str(payload))
        self.payload = payload


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[[dict], Any]

    def spec(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


@dataclass(frozen=True)
class CallRecord:
    name: str
    arguments: dict | str
    result: Any
    failed: bool


@dataclass
class LoopResult:
    text: str
    messages: list[dict]
    calls: list[CallRecord]
    steps: int
    stopped: bool          # True when the step limit ended the loop


def _arguments(call: ToolCall) -> dict | None:
    if isinstance(call.arguments, dict):
        return call.arguments
    try:
        parsed = json.loads(call.arguments or "{}")
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _run(call: ToolCall, tools: dict[str, Tool]) -> tuple[Any, bool]:
    tool = tools.get(call.name)
    if tool is None:
        return {"error": f"unknown tool {call.name}", "tools": sorted(tools)}, True
    args = _arguments(call)
    if args is None:
        return {"error": "arguments must be a JSON object"}, True
    try:
        return tool.run(args), False
    except ToolFailed as e:
        return {"error": e.payload}, True


def run_tools(llm: Llm, messages: list[dict], tools: list[Tool], max_steps: int) -> LoopResult:
    by_name = {t.name: t for t in tools}
    specs = [t.spec() for t in tools]
    transcript, new, calls = list(messages), [], []
    for step in range(1, max_steps + 1):
        reply = llm.chat(transcript, specs)
        if not reply.tool_calls:
            return LoopResult(reply.text, new, calls, step, stopped=False)
        assistant = {"role": "assistant", "content": reply.text or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments if isinstance(c.arguments, str)
                                                          else json.dumps(c.arguments)}} for c in reply.tool_calls]}
        transcript.append(assistant)
        new.append(assistant)
        for call in reply.tool_calls:
            result, failed = _run(call, by_name)
            calls.append(CallRecord(call.name, call.arguments, result, failed))
            msg = {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
            transcript.append(msg)
            new.append(msg)
    return LoopResult("", new, calls, max_steps, stopped=True)
