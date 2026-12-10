"""Export of a game played on the new services into the Step 0/1 harness layout, so the old reports run unchanged."""
import json
import re

from analysis.harness_format import llm_rows, to_lmvsgame, usage_lines

SEATS = {"ITALY": "ITALY", "AUSTRIA": "AUSTRIA"}
R_S = {"phase": "S1901M", "orders": {
    "ITALY": {"defaulted": False, "orders": [{"order": "A ROM - APU", "outcome": "succeeded"}, {"order": "A VEN H", "outcome": "succeeded", "implicit": True}]},
    "AUSTRIA": {"defaulted": True, "orders": [{"order": "A VIE H", "outcome": "succeeded", "implicit": True}]}},
    "centres_after": {"ITALY": ["ROM", "VEN"], "AUSTRIA": ["VIE"]}}
R_F = {"phase": "F1901M", "orders": {
    "ITALY": {"defaulted": False, "orders": [{"order": "A APU - TUN", "outcome": "succeeded"}, {"order": "A VEN H", "outcome": "succeeded", "implicit": True}]},
    "AUSTRIA": {"defaulted": False, "orders": [{"order": "A VIE - TRI", "outcome": "succeeded"}]}},
    "centres_after": {"ITALY": ["ROM", "VEN", "TUN"], "AUSTRIA": ["VIE"]}}
R_W = {"phase": "W1901A", "orders": {"ITALY": {"defaulted": False, "orders": [{"order": "A ROM B", "outcome": "succeeded"}]},
                                     "AUSTRIA": {"defaulted": True, "orders": []}},
       "centres_after": {"ITALY": ["ROM", "VEN", "TUN"], "AUSTRIA": ["VIE"]}}
FINAL = {"ITALY": {"units": ["A ROM", "A TUN", "A VEN"], "centres": ["ROM", "VEN", "TUN"]}, "AUSTRIA": {"units": ["A TRI"], "centres": ["VIE"]}}
LETTERS = [{"id": "1", "phase": "S1901M", "round": 1, "sender": "ITALY", "to": ["AUSTRIA"], "text": "My liege."},
           {"id": "2", "phase": "S1901M", "round": 2, "sender": "AUSTRIA", "to": ["ALL"], "text": "Peace."},
           {"id": "3", "phase": "F1901M", "round": 1, "sender": "ITALY", "to": ["AUSTRIA", "FRANCE"], "text": "Both of you."}]
STANCES = {"ITALY": [{"phase": "S1901M", "duty": "stance", "goals": ["Tunis"], "relationships": {"AUSTRIA": "Ally"}}]}


def game():
    return to_lmvsgame(SEATS, ["S1901M", "F1901M", "W1901A"], {"S1901M": R_S, "F1901M": R_F, "W1901A": R_W}, "S1902M", FINAL,
                       LETTERS, STANCES)


def test_phases_with_the_board_at_their_start():
    g = game()
    assert [p["name"] for p in g["phases"]] == ["S1901M", "F1901M", "W1901A", "S1902M"]
    s, f, w, last = g["phases"]
    assert s["state"]["units"] == {"ITALY": ["A ROM", "A VEN"], "AUSTRIA": ["A VIE"]}         # every unit has an outcome
    assert f["state"]["units"] == {"ITALY": ["A APU", "A VEN"], "AUSTRIA": ["A VIE"]}
    assert s["state"]["centers"] == {"ITALY": ["ROM", "VEN"], "AUSTRIA": ["VIE"]}
    assert w["state"]["centers"]["ITALY"] == ["ROM", "VEN", "TUN"]                       # after the fall
    assert last["state"] == {"units": {"ITALY": ["A ROM", "A TUN", "A VEN"], "AUSTRIA": ["A TRI"]},
                             "centers": {"ITALY": ["ROM", "VEN", "TUN"], "AUSTRIA": ["VIE"]}}


def test_orders_are_what_was_ordered_not_the_default_holds():
    s = game()["phases"][0]
    assert s["orders"] == {"ITALY": ["A ROM - APU"], "AUSTRIA": []}


def test_letters_one_per_recipient_and_all_becomes_global():
    s, f = game()["phases"][:2]
    assert [(m["sender"], m["recipient"], m["message"]) for m in s["messages"]] == [("ITALY", "AUSTRIA", "My liege."), ("AUSTRIA", "GLOBAL", "Peace.")]
    assert [m["recipient"] for m in f["messages"]] == ["AUSTRIA", "FRANCE"]


def test_agent_state_is_what_the_agent_held_during_the_phase():
    s, f, w, _ = game()["phases"]
    assert "ITALY" not in s["state_agents"]                      # nothing stated before the first result
    assert f["state_agents"]["ITALY"] == {"goals": ["Tunis"], "relationships": {"AUSTRIA": "Ally"}}
    assert w["state_agents"]["ITALY"]["goals"] == ["Tunis"]      # carried forward


def call(name, args):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": "x", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def test_llm_rows_keep_the_first_attempted_orders_and_the_private_notes():
    transcripts = {"ITALY": [
        {"phase": "S1901M", "duty": "negotiation", "messages": [call("submit_orders", {"orders": ["A ROM - NAP"]})], "text": "Austria trusts me."},
        {"phase": "S1901M", "duty": "negotiation", "messages": [], "text": "Round two: still loyal."},
        {"phase": "S1901M", "duty": "orders", "messages": [call("check_orders", {"orders": ["A ROM - TUN", "A VEN H"]}),
                                                            call("submit_orders", {"orders": ["A ROM - APU"]})], "text": "To Apulia."},
        {"phase": "F1901M", "duty": "orders", "failure": "429"}]}
    rows = {(r["response_type"], r["phase"]): r for r in llm_rows(transcripts, SEATS)}
    order = rows[("order_generation", "S1901M")]
    found = re.findall(r'"orders"\s*:\s*\[(.*?)\]', order["raw_response"], re.S)
    assert re.findall(r'["\']([AF] [^"\']+)["\']', found[-1]) == ["A ROM - TUN", "A VEN H"]   # what analyze.py reads
    assert order["power"] == "ITALY" and order["success"] == "Success" and "To Apulia." in order["raw_response"]
    assert rows[("negotiation_diary", "S1901M")]["raw_response"] == "Austria trusts me.\n\nRound two: still loyal."
    assert rows[("order_generation", "F1901M")]["success"] == "Failure: 429"


def test_usage_keeps_answered_calls_in_the_old_format():
    calls = [{"at": 1.0, "label": "ITALY", "s": 2.0, "status": 200, "in": 10, "out": 5, "usd": 0.001, "provider": "P", "served": "m", "finish": "stop", "ok": True, "error": None},
             {"at": 2.0, "label": "ITALY", "s": 0.1, "status": 429, "in": None, "out": None, "usd": 0.0, "provider": None, "served": None, "finish": None, "ok": False, "error": "rate"}]
    assert usage_lines(calls) == [{"t": 1.0, "s": 2.0, "in": 10, "out": 5, "reasoning": None, "usd": 0.001, "provider": "P",
                                   "served": "m", "finish": "stop", "ok": True}]
