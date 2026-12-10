"""The tool loop: the model calls tools until it answers in text, within a step limit."""
from agents.domain.toolloop import Reply, Tool, ToolCall, ToolFailed, run_tools


class ScriptedLlm:
    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, tools):
        self.seen.append(([dict(m) for m in messages], [t["function"]["name"] for t in tools]))
        return self.replies.pop(0)


def echo_tool(log):
    def run(args):
        log.append(args)
        return {"echo": args["x"]}
    return Tool("echo", "Echo x back.", {"type": "object", "properties": {"x": {"type": "string"}}}, run)


def test_tool_results_go_back_to_the_model_until_it_answers():
    log = []
    llm = ScriptedLlm([Reply(tool_calls=[ToolCall("c1", "echo", {"x": "hi"})]), Reply(text="done")])
    out = run_tools(llm, [{"role": "user", "content": "go"}], [echo_tool(log)], max_steps=5)
    assert out.text == "done" and log == [{"x": "hi"}]
    tool_msg = llm.seen[1][0][-1]
    assert tool_msg == {"role": "tool", "tool_call_id": "c1", "content": '{"echo": "hi"}'}
    assert llm.seen[0][1] == ["echo"]
    assert [c.name for c in out.calls] == ["echo"] and out.calls[0].result == {"echo": "hi"}


def test_failures_are_told_to_the_model_not_raised():
    def fail(_):
        raise ToolFailed({"code": "WRONG_STAGE", "detail": "Messages only during negotiation"})
    llm = ScriptedLlm([Reply(tool_calls=[ToolCall("a", "nope", {}), ToolCall("b", "fail", {}), ToolCall("c", "echo", "{not json")]),
                       Reply(text="ok")])
    run_tools(llm, [], [Tool("fail", "", {}, fail), echo_tool([])], max_steps=3)
    results = [m["content"] for m in llm.seen[1][0] if m["role"] == "tool"]
    assert "unknown tool" in results[0] and "WRONG_STAGE" in results[1] and "arguments" in results[2]


def test_the_step_limit_stops_the_loop():
    llm = ScriptedLlm([Reply(tool_calls=[ToolCall(str(i), "echo", {"x": "a"})]) for i in range(5)])
    out = run_tools(llm, [], [echo_tool([])], max_steps=2)
    assert out.text == "" and out.steps == 2 and out.stopped


def test_assistant_tool_calls_are_kept_in_the_transcript():
    llm = ScriptedLlm([Reply(text="thinking", tool_calls=[ToolCall("c1", "echo", {"x": "y"})]), Reply(text="end")])
    out = run_tools(llm, [], [echo_tool([])], max_steps=3)
    assistant = out.messages[0]
    assert assistant["role"] == "assistant" and assistant["content"] == "thinking"
    assert assistant["tool_calls"][0] == {"id": "c1", "type": "function", "function": {"name": "echo", "arguments": '{"x": "y"}'}}
