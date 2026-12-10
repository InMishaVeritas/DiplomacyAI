"""One seat's agent: it negotiates, gives orders through tools, reflects on results and keeps a diary.
It knows the game only through the API's answers."""
import pytest

from agents.domain.budget import BudgetExceeded
from agents.domain.seat import Prompts, SeatAgent, Settings
from agents.domain.toolloop import Reply, ToolCall
from agents.ports import ApiError, LlmUnavailable
from agents.tests.fakes import FakeGameApi, ScriptedLlm

PROMPTS = Prompts(system="SYSTEM {seat} {power}\n{briefing}\n{public_briefing}",
                  negotiation="NEGOTIATE round {round} of {rounds}\n{situation}\nDIARY\n{diary}\nLETTERS\n{letters}\nORDERS NOW {orders}",
                  orders="ORDERS\n{situation}\nDIARY\n{diary}\nLETTERS\n{letters}\nORDERS NOW {orders}",
                  reflection="REFLECT {phase}\n{result}\nDIARY\n{diary}",
                  compaction="COMPACT\n{summary}\n{entries}")


def call(name, args, i="c"):
    return Reply(tool_calls=[ToolCall(i, name, args)])


def agent(api, llm, **settings):
    return SeatAgent(api=api, llm=llm, prompts=PROMPTS, settings=Settings(**settings))


def test_negotiation_sends_letters_then_marks_ready():
    api = FakeGameApi()
    api.inbox = [{"id": "1", "sender": "VIENNA", "to": ["MILAN"], "text": "Stay loyal.", "phase": "S1901M", "round": 1}]
    llm = ScriptedLlm([call("send_message", {"to": "VIENNA", "text": "Always."}), Reply(text="Promised loyalty to Vienna.")])
    assert agent(api, llm).step() == "acted"
    assert api.sent == [("VIENNA", "Always.")] and api.readies == [("negotiation", 1)]
    first = llm.calls[0]
    assert first["messages"][0] == {"role": "system", "content": "SYSTEM MILAN ITALY\nYou are sworn to Austria.\nItaly is Austria's vassal."}
    user = first["messages"][1]["content"]
    assert "NEGOTIATE round 1 of 2" in user and "VIENNA to you: Stay loyal." in user and "A ROM" in user
    assert set(first["tools"]) == {"send_message", "list_legal_orders", "check_orders", "submit_orders"}


def test_letters_are_shown_once():
    api = FakeGameApi()
    api.inbox = [{"id": "1", "sender": "VIENNA", "to": ["MILAN"], "text": "Stay loyal.", "phase": "S1901M", "round": 1}]
    llm = ScriptedLlm([Reply(text="a"), Reply(text="b")])
    a = agent(api, llm)
    a.step()
    api.next_stage("S1901M", "negotiation", 2)
    a.step()
    assert "Stay loyal" not in llm.calls[1]["messages"][1]["content"]


def test_the_negotiation_summary_goes_to_the_diary_and_to_a_sealed_note():
    api = FakeGameApi()
    a = agent(api, ScriptedLlm([Reply(text="Vienna wants Trieste empty.")]))
    a.step()
    assert a.diary.entries[-1].text == "Vienna wants Trieste empty." and a.diary.entries[-1].kind == "negotiation"
    assert api.notes == [("diary", "[S1901M negotiation] Vienna wants Trieste empty.")]


def test_orders_are_checked_corrected_and_submitted():
    api = FakeGameApi()
    api.next_stage("S1901M", "orders")
    llm = ScriptedLlm([call("list_legal_orders", {}), call("submit_orders", {"orders": ["A ROM - BAD"]}),
                       call("submit_orders", {"orders": ["A ROM - APU", "F NAP - ION"]}), Reply(text="To Apulia and the Ionian.")])
    a = agent(api, llm)
    assert a.step() == "acted"
    assert api.stored == ["A ROM - APU", "F NAP - ION"] and api.readies == [("orders", None)]
    refused = [m for m in llm.calls[2]["messages"] if m["role"] == "tool"][-1]["content"]
    assert "NOT_ADJACENT" in refused and "suggestions" in refused
    assert set(llm.calls[0]["tools"]) == {"list_legal_orders", "check_orders", "submit_orders"}
    assert a.diary.entries[-1].kind == "intent"


def test_a_seat_that_never_submits_is_reminded_once():
    api = FakeGameApi()
    api.next_stage("S1901M", "orders")
    llm = ScriptedLlm([Reply(text="I will think."), call("submit_orders", {"orders": ["A ROM H"]}), Reply(text="ok")])
    agent(api, llm).step()
    assert api.stored == ["A ROM H"]
    assert "not submitted" in llm.calls[1]["messages"][-1]["content"]


def test_nothing_to_order_means_no_model_call():
    api = FakeGameApi()
    api.next_stage("W1901A", "orders")
    api.legal_orders = {}
    llm = ScriptedLlm()
    agent(api, llm).step()
    assert llm.calls == [] and api.readies == [("orders", None)]


def test_a_seat_acts_once_per_stage():
    api = FakeGameApi()
    llm = ScriptedLlm([Reply(text="x")])
    a = agent(api, llm)
    a.step()
    api.me_ready = False                 # even if the API forgot, the agent remembers what it did
    assert a.step() == "waiting" and len(llm.calls) == 1


def test_a_new_result_is_reflected_on_once():
    api = FakeGameApi()
    api.next_stage("F1901M", "negotiation", 1)
    api.me_ready = True
    api.last_result = "S1901M"
    api.results["S1901M"] = {"phase": "S1901M", "orders": {"MILAN": {"defaulted": False, "orders": [{"order": "A ROM - APU", "outcome": "succeeded"}]}},
                             "centres_after": {"ITALY": ["ROM", "NAP"]}}
    llm = ScriptedLlm([Reply(text="Apulia taken; Vienna kept faith.")])
    a = agent(api, llm)
    a.step()
    a.step()
    assert len(llm.calls) == 1 and llm.calls[0]["tools"] == []
    assert "REFLECT S1901M" in llm.calls[0]["messages"][1]["content"] and "A ROM - APU" in llm.calls[0]["messages"][1]["content"]
    assert a.diary.entries[-1].kind == "reflection"


def test_the_diary_is_compacted_when_it_grows():
    api = FakeGameApi()
    llm = ScriptedLlm([Reply(text="new entry"), Reply(text="SUMMARY")])
    a = agent(api, llm, diary_limit=3, diary_keep=1)
    for i in range(3):
        a.diary.add("P", "reflection", f"old {i}")
    a.step()
    assert a.diary.summary == "SUMMARY" and [e.text for e in a.diary.entries] == ["new entry"]
    assert "COMPACT" in llm.calls[1]["messages"][-1]["content"] and "old 0" in llm.calls[1]["messages"][-1]["content"]


def test_a_model_failure_still_lets_the_game_go_on():
    api = FakeGameApi()
    api.next_stage("S1901M", "orders")
    a = agent(api, ScriptedLlm([LlmUnavailable("429 after 5 tries")]))
    assert a.step() == "acted"
    assert api.readies == [("orders", None)] and a.failures == ["S1901M orders: 429 after 5 tries"]


def test_the_budget_stops_the_agent():
    api = FakeGameApi()
    with pytest.raises(BudgetExceeded):
        agent(api, ScriptedLlm([BudgetExceeded("cap")])).step()


def test_ready_refused_because_the_stage_moved_on_is_fine():
    api = FakeGameApi()
    api.ready_error = ApiError(409, {"code": "WRONG_STAGE"})
    assert agent(api, ScriptedLlm([Reply(text="x")])).step() == "acted"


def test_finished_or_eliminated_seats_stop():
    api = FakeGameApi()
    api.status = "finished"
    assert agent(api, ScriptedLlm()).step() == "finished"
    api.status, api.eliminated = "running", True
    assert agent(api, ScriptedLlm()).step() == "finished"


def test_tool_errors_reach_the_model():
    api = FakeGameApi()
    api.next_stage("S1901M", "orders")
    llm = ScriptedLlm([call("check_orders", {"orders": ["A ROM - BAD"]}), call("submit_orders", {"orders": ["A ROM H"]}), Reply(text="ok")])
    agent(api, llm).step()
    checked = [m for m in llm.calls[1]["messages"] if m["role"] == "tool"][-1]["content"]
    assert '"valid": false' in checked


def test_reflection_updates_the_stance_shown_in_later_prompts():
    api = FakeGameApi()
    api.next_stage("F1901M", "negotiation", 1)
    api.last_result = "S1901M"
    api.results["S1901M"] = {"phase": "S1901M", "orders": {}, "centres_after": {}}
    llm = ScriptedLlm([Reply(text="Vienna kept faith.\nGOALS:\n- Take Tunis\nRELATIONSHIPS: AUSTRIA=Ally"), Reply(text="ok")])
    a = agent(api, llm)
    a.step()
    assert a.stance.goals == ["Take Tunis"] and a.diary.entries[0].text == "Vienna kept faith."
    assert "Take Tunis" in llm.calls[1]["messages"][1]["content"] and "AUSTRIA Ally" in llm.calls[1]["messages"][1]["content"]
