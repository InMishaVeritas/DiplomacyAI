"""ADR-002 milestone 4: one human seat (scripted here, through the endpoints the web client uses) against six courts."""
import pytest
from fastapi.testclient import TestClient

from api.wiring import make_api_app
from court.runner import run_in_turns
from court.wiring import make_courts
from engine.wiring import make_engine_app
from scenarios.courts import COURTS
from scenarios.step1 import game_body

ADMIN = "admin-test-key"
HUMAN = "ITALY"


class ScriptedHuman:
    """Does what a player does in the page: reads, proposes, tries a what-if, picks legal orders, says ready."""

    def __init__(self, api, gid, key):
        self.api, self.gid, self.h = api, gid, {"Authorization": f"Bearer {key}"}
        self.proposal_id, self.simulated, self.seen = None, None, set()

    def call(self, method, path, **kw):
        r = self.api.request(method, f"/v1/games/{self.gid}{path}", headers=self.h, **kw)
        assert r.status_code < 400, (path, r.status_code, r.text)
        return r.json() if r.content else None

    def step(self):
        game, view = self.call("GET", ""), self.call("GET", "/view")
        if game["status"] != "running":
            return "finished"
        self.seen |= {e["type"] for e in self.call("GET", "/events")["events"]}
        if view["me"].get("ready") or view["stage"] not in ("negotiation", "orders"):
            return "waiting"
        if view["stage"] == "negotiation" and view["phase"] == "S1901M" and view["round"] == 1:
            self.proposal_id = self.call("POST", "/messages", json={
                "to": "AUSTRIA", "text": "Let us keep the peace, my liege.", "content": {"kind": "proposal", "terms": [
                    {"by": "ITALY", "type": "keep_out", "provinces": ["TRI"]},
                    {"by": "AUSTRIA", "type": "non_aggression", "toward": "ITALY"}]}})["id"]
        if view["stage"] == "orders":
            legal = self.call("GET", "/orders/legal")
            if view["phase"] == "S1901M":
                self.simulated = self.call("POST", "/orders/simulate", json={"orders": {"ITALY": ["A VEN - TYR"]}})
            chosen = [next((o for o in opts if o.endswith(" H") or o.endswith(" B") or o.endswith(" D")), opts[0])
                      for opts in legal["orders"].values()][: abs(legal.get("builds_allowed") or 0) or None]
            if chosen:
                self.call("PUT", "/orders", json={"orders": chosen})
        self.call("POST", "/ready", json={"stage": view["stage"]} | ({"round": view["round"]} if view.get("round") else {}))
        return "acted"

    def wait(self, seconds):
        pass


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("human_seat")
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    with engine, api:
        created = api.post("/v1/games", json=game_body(end_year=1902, negotiation_rounds=2),
                           headers={"Authorization": f"Bearer {ADMIN}"}).json()
        keys = created["seat_keys"]
        seats = make_courts(api, created["game_id"], {s: k for s, k in keys.items() if s != HUMAN}, COURTS)
        human = ScriptedHuman(api, created["game_id"], keys[HUMAN])
        run_in_turns({HUMAN: human, **seats}, max_rounds=500)
        yield api, created, human


def test_the_game_reaches_its_end_with_the_human_ordering(played):
    api, created, human = played
    h = {"Authorization": f"Bearer {created['observer_key']}"}
    assert api.get(f"/v1/games/{created['game_id']}", headers=h).json()["status"] == "finished"
    result = api.get(f"/v1/games/{created['game_id']}/phases/S1901M/result", headers=h).json()
    assert result["orders"][HUMAN]["defaulted"] is False


def test_a_court_answers_the_human_and_the_bargain_is_judged(played):
    api, created, human = played
    msgs = human.call("GET", "/messages")["messages"]
    reply = [m for m in msgs if m["sender"] == "AUSTRIA" and m.get("reply_to") == human.proposal_id]
    assert len(reply) == 1 and reply[0]["content"]["kind"] == "answer" and reply[0]["text"]
    if reply[0]["content"]["answer"] == "accept":
        made = human.call("GET", "/commitments")["commitments"]
        assert any(v["phase"] == "S1901M" for c in made for v in c["verdicts"])
    assert {"message_received", "phase_resolved"} <= human.seen


def test_the_what_if_answered(played):
    _, _, human = played
    assert human.simulated["phase"] == "S1901M" and "ITALY" in human.simulated["orders"]
