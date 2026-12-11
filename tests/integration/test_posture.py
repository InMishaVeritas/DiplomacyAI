"""ADR-002 milestone 6 on the real stack, with a scripted counsel in place of the model.

The court takes counsel at the start, each winter, and when a person makes it an offer; the posture decides what
the ledger alone would refuse (an alliance with a ruler it has no history with); each posture is sealed in the
court's journal until the end; and a court whose counsel fails plays on by its rules."""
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
ENTENTE = {"kind": "proposal", "terms": [{"by": "ITALY", "type": "alliance", "toward": "TURKEY", "against": "AUSTRIA"},
                                         {"by": "TURKEY", "type": "alliance", "toward": "ITALY", "against": "AUSTRIA"}]}
PEACE = {"kind": "proposal", "terms": [{"by": "ITALY", "type": "non_aggression", "toward": "TURKEY"},
                                       {"by": "TURKEY", "type": "non_aggression", "toward": "ITALY"}]}


class ScriptedCounsel:
    def __init__(self, broken_for: str):
        self.broken_for, self.calls = broken_for, []

    def advise(self, briefing, situation, me, others, places, promises):
        self.calls.append({"me": me, "season": situation.split(".")[0].removeprefix("It is "), "situation": situation,
                           "briefing": briefing, "others": others, "promises": promises})
        if me == self.broken_for:
            raise RuntimeError("model down")
        if me == "TURKEY":
            return {"stances": {"ITALY": "Ally", "AUSTRIA": "Suspicious"}, "targets": ["BUL"], "intent": "Strike Austria with Italy."}
        return {"stances": {}, "targets": [], "intent": f"{me} watches and waits."}


class Diplomat:
    """Offers Turkey an entente in Spring and peace in Autumn, waits for each answer, then holds and says ready."""

    def __init__(self, api, gid, key):
        self.api, self.gid, self.h = api, gid, {"Authorization": f"Bearer {key}"}
        self.offers, self.answers, self.patience = {}, {}, 30

    def call(self, method, path, **kw):
        r = self.api.request(method, f"/v1/games/{self.gid}{path}", headers=self.h, **kw)
        assert r.status_code < 400, (path, r.status_code, r.text)
        return r.json() if r.content else None

    def step(self):
        game, view = self.call("GET", ""), self.call("GET", "/view")
        if game["status"] != "running":
            return "finished"
        if view["me"].get("ready") or view["stage"] != "orders":
            return "waiting"
        offer = {"S1901M": ENTENTE, "F1901M": PEACE}.get(view["phase"])
        if offer and view["phase"] not in self.offers:
            self.offers[view["phase"]] = self.call("POST", "/messages", json={"to": "TURKEY", "text": "A proposal.", "content": offer})["id"]
            return "acted"
        if offer and view["phase"] not in self.answers:
            got = [m for m in self.call("GET", "/messages")["messages"] if m.get("reply_to") == self.offers[view["phase"]]]
            if not got:
                self.patience -= 1
                assert self.patience > 0, "Turkey never answered"
                return "waiting"
            self.answers[view["phase"]] = got[0]["content"]["answer"]
        legal = self.call("GET", "/orders/legal")
        holds = [next((o for o in opts if o.endswith((" H", " B", " D"))), opts[0]) for opts in legal["orders"].values()]
        if holds and not legal.get("builds_allowed"):
            self.call("PUT", "/orders", json={"orders": holds})
        self.call("POST", "/ready", json={"stage": "orders"})
        return "acted"

    def wait(self, seconds):
        pass


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("posture")
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    with engine, api:
        created = api.post("/v1/games", json=game_body(end_year=1902, negotiation_rounds=0),
                           headers={"Authorization": f"Bearer {ADMIN}"}).json()
        keys = created["seat_keys"]
        counsel = ScriptedCounsel(broken_for="FRANCE")
        courts = make_courts(api, created["game_id"], {s: k for s, k in keys.items() if s != HUMAN}, COURTS,
                             voice_to={HUMAN}, counsel=counsel)
        human = Diplomat(api, created["game_id"], keys[HUMAN])
        run_in_turns({HUMAN: human, **courts}, max_rounds=400)
        yield api, created, human, counsel, courts


def seasons(counsel, me):
    return [c["season"] for c in counsel.calls if c["me"] == me]


def test_counsel_at_the_start_and_each_winter_and_never_twice_a_season(played):
    _, _, _, counsel, _ = played
    for me in ("AUSTRIA", "ENGLAND", "GERMANY", "RUSSIA"):
        assert seasons(counsel, me)[:2] == ["Spring 1901", "Winter 1901 (builds)"], me
        assert len(seasons(counsel, me)) == len(set(seasons(counsel, me))), me


def test_a_persons_offer_calls_for_counsel_before_winter(played):
    _, _, _, counsel, _ = played
    assert "Autumn 1901" in seasons(counsel, "TURKEY") and "Autumn 1901" not in seasons(counsel, "RUSSIA")
    autumn = next(c for c in counsel.calls if c["me"] == "TURKEY" and c["season"] == "Autumn 1901")
    assert "from ITALY: Italy will not move against me" in autumn["situation"]


def test_the_posture_decides_an_alliance_the_ledger_alone_would_refuse(played):
    _, _, human, _, _ = played
    assert human.answers["S1901M"] == "accept"


def test_the_counsel_reads_the_whole_briefing_and_no_other_court_sees_the_posture(played):
    api, created, human, counsel, _ = played
    turkey = next(c for c in counsel.calls if c["me"] == "TURKEY")
    assert "secret ambition" in turkey["briefing"].lower() and "ITALY" in turkey["others"] and "TURKEY" not in turkey["others"]
    msgs = human.call("GET", "/messages")["messages"]
    assert not any("Strike Austria" in m["text"] for m in msgs)


def test_each_posture_is_sealed_in_the_journal_and_revealed_at_the_end(played):
    api, created, human, _, _ = played
    notes = human.call("GET", "/notes?seat=TURKEY")["notes"]
    intents = [n for n in notes if n["kind"] == "intent"]
    assert intents and intents[0]["phase"] == "S1901M"
    assert intents[0]["text"].startswith("Spring 1901: ") and "S1901M" not in intents[0]["text"]
    assert "Strike Austria with Italy." in intents[0]["text"] and "ITALY Ally" in intents[0]["text"] and "BUL" in intents[0]["text"]


def test_a_failing_counsel_leaves_the_court_on_its_rules(played):
    api, created, human, counsel, courts = played
    assert any(c["me"] == "FRANCE" for c in counsel.calls)
    assert any(f.startswith("counsel:") for f in courts["FRANCE"].failures)
    assert courts["FRANCE"].posture.source == "rules"
    assert not [n for n in human.call("GET", "/notes?seat=FRANCE")["notes"] if n["kind"] == "intent"]
