"""Seven seat agents play the Step 1 scenario through the real API and engine, with a stand-in model.

The stand-in model knows no rule either: it asks for the legal orders and picks from that list. If the API
refuses its set, it takes the first suggestion. The test checks that the layers fit together end to end.
"""
import json

import pytest
from fastapi.testclient import TestClient

from agents.domain.seat import Settings
from agents.domain.toolloop import Reply, ToolCall
from agents.runner import run_in_turns
from agents.wiring import make_agents
from api.wiring import make_api_app
from engine.wiring import make_engine_app
from scenarios.step1 import game_body

ADMIN = "admin-key"


class StandInModel:
    def __init__(self, seat):
        self.seat, self.n = seat, 0

    def chat(self, messages, tools):
        self.n += 1
        names = [t["function"]["name"] for t in tools]
        last = messages[-1]
        if not names:
            return Reply(text=f"{self.seat} notes what happened.")
        if last["role"] == "user" and "send_message" in names:
            return Reply(tool_calls=[ToolCall(f"m{self.n}", "send_message", {"to": "ALL", "text": f"{self.seat} wishes peace."})])
        if last["role"] == "user":
            return Reply(tool_calls=[ToolCall(f"l{self.n}", "list_legal_orders", {})])
        result = json.loads(last["content"])
        if "orders" in result and isinstance(result["orders"], dict):          # the legal orders came back
            options = [opts for opts in result["orders"].values() if opts]
            builds = result.get("builds_allowed") or 0
            chosen = [opts[0] for opts in options][: abs(builds) if builds else None]
            return Reply(tool_calls=[ToolCall(f"s{self.n}", "submit_orders", {"orders": chosen})])
        if "error" in result:                                              # refused: take the API's suggestions
            fixed = [v["order"] if v["valid"] else (v.get("suggestions") or [None])[0] for v in result["error"]["check"]["verdicts"]]
            return Reply(tool_calls=[ToolCall(f"s{self.n}", "submit_orders", {"orders": [o for o in fixed if o]})])
        return Reply(text=f"{self.seat} has written to everyone and given orders.")


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("agents_play")
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    with engine, api:            # one event loop per client for the whole game, not one per request
        created = api.post("/v1/games", json=game_body(end_year=1901, negotiation_rounds=1),
                           headers={"Authorization": f"Bearer {ADMIN}"}).json()
        agents = make_agents(api, created["game_id"], created["seat_keys"], StandInModel, tmp / "run", Settings(max_tool_steps=6))
        run_in_turns(agents, max_rounds=200)
        yield api, created, agents, tmp / "run"


def get(api, created, path):
    return api.get(f"/v1/games/{created['game_id']}{path}", headers={"Authorization": f"Bearer {created['observer_key']}"}).json()


def test_the_game_reaches_its_end_with_every_seat_ordering(played):
    api, created, agents, _ = played
    assert get(api, created, "")["status"] == "finished"
    for phase in ("S1901M", "F1901M"):
        result = get(api, created, f"/phases/{phase}/result")
        assert [s for s, o in result["orders"].items() if o["defaulted"]] == [], phase       # every seat has units in 1901
    assert all(a.failures == [] for a in agents.values())


def test_letters_diaries_and_ambitions_are_there(played):
    api, created, agents, run_dir = played
    letters = get(api, created, "/messages")["messages"]
    assert {m["sender"] for m in letters} == set(agents)
    notes = get(api, created, "/notes")["notes"]
    assert {n["seat"] for n in notes} == set(agents) and any("[S1901M reflection]" in n["text"] for n in notes)
    grades = get(api, created, "/ambitions")
    assert len(grades) == 7 and all(g["grades"][0]["year"] == 1901 for g in grades)
    transcript = (run_dir / "italy_transcript.jsonl").read_text().splitlines()
    assert any(json.loads(line)["duty"] == "orders" for line in transcript)


def test_the_export_feeds_the_step1_report_unchanged(played, tmp_path):
    """The exported run reads like a harness run: step1/ambitions.py grades it as the engine did."""
    from analysis.export_run import export
    from step1 import ambitions as report
    api, created, agents, run_dir = played
    export(api, created["game_id"], created["observer_key"], run_dir)
    report.main(run_dir)
    text = (run_dir / "step1_report.md").read_text()
    engine_grades = {a["seat"]: a["grades"][0]["grade"] for a in get(api, created, "/ambitions")}
    for power, grade in engine_grades.items():
        assert f"| {power} | {grade} (" in text, power
    g = json.loads((run_dir / "game" / "lmvsgame.json").read_text())
    played_phases = api.get(f"/v1/games/{created['game_id']}/phases", headers={"Authorization": f"Bearer {created['observer_key']}"}).json()
    assert [p["name"] for p in g["phases"]] == played_phases and played_phases[-1] == "S1902M"
    assert sum(len(p["messages"]) for p in g["phases"]) > 0
    assert (run_dir / "usage.jsonl").exists() and (run_dir / "game" / "llm_responses.csv").read_text().count("order_generation") >= 7
