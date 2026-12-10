"""Engine service + API service wired over HTTP, played by scripted seats through the public API only.
Every response is checked against docs/api/openapi.yaml by ContractClient."""
import pytest
from fastapi.testclient import TestClient

from api.wiring import make_api_app
from engine.wiring import make_engine_app
from tests.integration.contract import SPEC, ContractClient

ADMIN_KEY = "admin-test-key"
POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]
LIBERTY = {"kind": "Liberty", "text": "Free your house.",
           "full": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]},
                                                     {"type": "centres_vs", "other": "AUSTRIA", "op": ">="}]},
           "partial": {"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]}}


@pytest.fixture
def stack(tmp_path):
    engine_http = TestClient(make_engine_app(tmp_path / "engine.db"), base_url="http://engine")
    api_app = make_api_app(engine_client=engine_http, db_path=str(tmp_path / "api.db"), admin_key=ADMIN_KEY, tick_seconds=0)
    return TestClient(api_app)


@pytest.fixture
def api(stack):
    return ContractClient(stack)


@pytest.fixture
def game(api):
    seats = [{"seat": p, "power": p} for p in POWERS]
    seats[POWERS.index("ITALY")] |= {"briefing": "You are sworn to Austria.", "ambition": LIBERTY}
    r = api.as_(ADMIN_KEY).post("/games", json={"map": "standard", "seats": seats, "public_briefing": "Italy is Austria's vassal.",
                                                "rules": {"max_year": 1901, "negotiation_rounds": 1}, "label": "integration"})
    assert r.status_code == 201
    body = r.json()
    return body["game_id"], {s: api.as_(k) for s, k in body["seat_keys"].items()}, api.as_(body["observer_key"])


def ready_all(gid, seats, stage, round=None):
    for client in seats.values():
        body = {"stage": stage} | ({"round": round} if round else {})
        assert client.post(f"/games/{gid}/ready", json=body).status_code == 204


def test_every_contract_operation_is_served(stack):
    served = {(m, r.path.removeprefix("/v1")) for r in stack.app.routes if hasattr(r, "methods") for m in r.methods}
    for path, ops in SPEC["paths"].items():
        for method in ops:
            assert (method.upper(), path) in served, f"{method.upper()} {path} not implemented"


def test_keys_are_required_and_bounded(api, game):
    gid, seats, _ = game
    assert api.get(f"/games/{gid}/view").status_code == 401
    r = seats["ITALY"].get(f"/games/{gid}/view?seat=AUSTRIA")
    assert (r.status_code, r.json()["code"]) == (403, "FORBIDDEN_SEAT")
    assert seats["ITALY"].post("/games", json={"seats": []}).status_code == 403


def test_a_year_of_play_through_the_api(game):
    gid, seats, observer = game
    italy, austria = seats["ITALY"], seats["AUSTRIA"]

    # S1901M, negotiation round 1
    view = italy.get(f"/games/{gid}/view").json()
    assert (view["phase"], view["stage"], view["round"], view["me"]["briefing"]) == ("S1901M", "negotiation", 1, "You are sworn to Austria.")
    assert italy.post(f"/games/{gid}/messages", json={"to": "AUSTRIA", "text": "Your loyal vassal awaits orders."}).status_code == 201
    assert austria.get(f"/games/{gid}/view").json()["unread_messages"] == 1
    assert [m["text"] for m in austria.get(f"/games/{gid}/messages").json()["messages"]] == ["Your loyal vassal awaits orders."]

    # an invalid order comes back with its reason and suggestions, nothing stored
    check = italy.post(f"/games/{gid}/orders/check", json={"orders": ["A ROM - TUN"]}).json()
    assert check["verdicts"][0]["code"] == "NO_CONVOY_PATH" and check["verdicts"][0]["suggestions"]
    refused = italy.put(f"/games/{gid}/orders", json={"orders": ["A ROM - TUN"]})
    assert refused.status_code == 422

    italy.put(f"/games/{gid}/orders", json={"orders": ["F NAP - ION", "A ROM - APU", "A VEN H"]})
    austria.put(f"/games/{gid}/orders", json={"orders": ["A VIE - TRI", "F TRI - ALB", "A BUD - SER"]})
    ready_all(gid, seats, "negotiation", 1)
    assert italy.get(f"/games/{gid}").json()["stage"] == "orders"
    assert italy.post(f"/games/{gid}/messages", json={"to": "AUSTRIA", "text": "late"}).json()["code"] == "WRONG_STAGE"
    ready_all(gid, seats, "orders")

    # resolved: results say who defaulted; the board moved
    result = observer.get(f"/games/{gid}/phases/S1901M/result").json()
    assert result["orders"]["ITALY"]["defaulted"] is False and result["orders"]["FRANCE"]["defaulted"] is True
    assert italy.get(f"/games/{gid}").json()["phase"] == "F1901M"

    # F1901M: Italy convoys to Tunis, Austria takes Serbia; nobody else orders
    ready_all(gid, seats, "negotiation", 1)
    italy.put(f"/games/{gid}/orders", json={"orders": ["F ION C A APU - TUN", "A APU - TUN"]})
    ready_all(gid, seats, "orders")
    assert italy.get(f"/games/{gid}").json()["phase"] == "W1901A"

    # W1901A: builds; then max_year 1901 ends the game
    builds = italy.get(f"/games/{gid}/orders/legal").json()
    assert builds["builds_allowed"] == 1
    italy.put(f"/games/{gid}/orders", json={"orders": ["F NAP B"]})
    italy.post(f"/games/{gid}/notes", json={"kind": "diary", "text": "Tunis is mine. Austria grows too; patience."})
    ready_all(gid, {s: seats[s] for s in ("AUSTRIA", "ITALY")}, "orders")     # only they owe builds

    g = observer.get(f"/games/{gid}").json()
    assert g["status"] == "finished"
    assert austria.get(f"/games/{gid}/notes?seat=ITALY").json()["notes"][0]["text"].startswith("Tunis")   # the reveal
    assert [e["type"] for e in italy.get(f"/games/{gid}/events").json()["events"]][-1] == "game_finished"
    grades = italy.get(f"/games/{gid}/ambitions").json()[0]["grades"]
    assert grades == [{"year": 1901, "grade": "full"}]          # ROM NAP VEN TUN, 4 centres vs Austria's 4
    acts = observer.get(f"/games/{gid}/acts").json()["acts"]
    assert any(a["type"] == "captured_centre" and a["by"] == "ITALY" and a["province"] == "TUN" for a in acts)
    assert italy.put(f"/games/{gid}/orders", json={"orders": []}).json()["code"] == "GAME_FINISHED"


def test_call_log_records_who_did_what(game):
    gid, seats, observer = game
    seats["ITALY"].post(f"/games/{gid}/messages", json={"to": "AUSTRIA", "text": "hello"})
    entries = observer.get(f"/games/{gid}/log").json()["entries"]
    sent = [e for e in entries if e["method"] == "POST" and e["path"].endswith("/messages")]
    assert sent and sent[0]["seat"] == "ITALY" and sent[0]["status"] == 201 and sent[0]["request"]["text"] == "hello"
    assert seats["ITALY"].get(f"/games/{gid}/log").status_code == 403


def test_long_poll_and_stream(game, stack):
    gid, seats, _ = game
    first = seats["ITALY"].get(f"/games/{gid}/events").json()
    assert seats["ITALY"].get(f"/games/{gid}/events?after={first['cursor']}&wait=0").json()["events"] == []
    with stack.stream("GET", f"/v1/games/{gid}/events/stream", headers={"Authorization": f"Bearer {seats['ITALY'].key}"},
                      params={"limit": 1}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        lines = [line for line in r.iter_lines() if line.startswith("data:")]
    assert '"phase_started"' in lines[0]


def test_fork_and_map(api, game):
    gid, seats, _ = game
    ready_all(gid, seats, "negotiation", 1)
    ready_all(gid, seats, "orders")
    forked = api.as_(ADMIN_KEY).post(f"/games/{gid}/fork", json={"from_phase": "S1901M"}).json()
    replay = api.as_(forked["seat_keys"]["ITALY"])
    assert replay.get(f"/games/{forked['game_id']}").json()["phase"] == "S1901M"
    m = replay.get("/maps/standard").json()
    assert len([p for p in m["provinces"] if p["supply_centre"]]) == 34
    picture = replay.get("/maps/standard/image")
    assert picture.status_code == 200 and len(picture.json()["centres"]) == 34


def test_a_promise_made_accepted_broken_and_judged(game):
    """ADR-002 end to end: structured proposal, acceptance, commitments, the engine's verdict, what-if."""
    gid, seats, observer = game
    italy, austria = seats["ITALY"], seats["AUSTRIA"]
    offer = italy.post(f"/games/{gid}/messages", json={"to": "AUSTRIA", "text": "I will stay out of Tyrolia.", "content": {
        "kind": "proposal", "terms": [{"by": "ITALY", "type": "keep_out", "provinces": ["TYR"]},
                                      {"by": "AUSTRIA", "type": "non_aggression", "toward": "ITALY"}]}}).json()
    assert austria.get(f"/games/{gid}/messages").json()["messages"][0]["content"]["kind"] == "proposal"
    assert austria.post(f"/games/{gid}/messages", json={"to": "ITALY", "reply_to": offer["id"],
                                                         "content": {"kind": "answer", "answer": "accept"}}).status_code == 201
    assert len(italy.get(f"/games/{gid}/commitments").json()["commitments"]) == 2
    assert seats["FRANCE"].get(f"/games/{gid}/commitments").json()["commitments"] == []

    what_if = seats["FRANCE"].post(f"/games/{gid}/orders/simulate", json={"orders": {"ITALY": ["A VEN - TYR"], "AUSTRIA": ["A VIE - TYR"]}}).json()
    assert {o["order"]: o["outcome"] for o in what_if["orders"]["ITALY"]["orders"]}["A VEN - TYR"] == "bounced"
    assert seats["FRANCE"].post(f"/games/{gid}/orders/simulate", json={"orders": {"ITALY": ["A VEN - MOS"]}}).status_code == 422

    italy.put(f"/games/{gid}/orders", json={"orders": ["A VEN - TYR"]})          # the betrayal
    ready_all(gid, seats, "negotiation", 1)
    ready_all(gid, seats, "orders")
    verdicts = {c["term"]["type"]: c["verdicts"] for c in observer.get(f"/games/{gid}/commitments").json()["commitments"]}
    assert verdicts == {"keep_out": [{"phase": "S1901M", "verdict": "broken"}], "non_aggression": [{"phase": "S1901M", "verdict": "kept"}]}
    judged = [e for e in austria.get(f"/games/{gid}/events").json()["events"] if e["type"] == "commitment_judged"]
    assert {e["verdict"] for e in judged} == {"broken", "kept"}
