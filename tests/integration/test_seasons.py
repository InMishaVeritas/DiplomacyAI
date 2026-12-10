"""Seasons on the real stack (negotiation_rounds 0): each season is one stage where seats talk and order, and it
resolves when all are ready. Courts answer mail as it comes, hold their ready until their own offers are answered
(or the other side is ready), and re-plan their orders when a deal is sealed."""
import pytest
from fastapi.testclient import TestClient

from api.wiring import make_api_app
from court.runner import run_in_turns
from court.wiring import make_courts
from engine.wiring import make_engine_app
from scenarios.courts import COURTS
from scenarios.step1 import game_body
from tests.integration.test_free_text import DEAL, ScriptedEar, ScriptedVoice

ADMIN = "admin-test-key"
HUMAN = "ITALY"


def stack(tmp):
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    return engine, api


def create(api, end_year):
    return api.post("/v1/games", json=game_body(end_year=end_year, negotiation_rounds=0),
                    headers={"Authorization": f"Bearer {ADMIN}"}).json()


def observe(api, created, path):
    return api.get(f"/v1/games/{created['game_id']}{path}", headers={"Authorization": f"Bearer {created['observer_key']}"}).json()


@pytest.fixture(scope="module")
def courts_only(tmp_path_factory):
    engine, api = stack(tmp_path_factory.mktemp("seasons_ai"))
    with engine, api:
        created = create(api, 1902)
        run_in_turns(make_courts(api, created["game_id"], created["seat_keys"], COURTS), max_rounds=400)
        yield api, created


def test_courts_play_seasons_to_the_end(courts_only):
    api, created = courts_only
    game = observe(api, created, "")
    assert game["status"] == "finished" and game["round"] is None


def test_every_offer_between_courts_is_answered_within_its_season(courts_only):
    api, created = courts_only
    msgs = observe(api, created, "/messages")["messages"]
    offers = [m for m in msgs if (m.get("content") or {}).get("kind") == "proposal"]
    answered = {str(m["reply_to"]) for m in msgs if (m.get("content") or {}).get("kind") == "answer"}
    assert offers and all(str(o["id"]) in answered for o in offers)
    assert {o["phase"] for o in offers} >= {"S1901M", "F1901M"}


def test_deals_made_in_a_season_are_judged(courts_only):
    api, created = courts_only
    made = observe(api, created, "/commitments")["commitments"]
    assert made and any(v["phase"] == "S1901M" for c in made for v in c["verdicts"])


class SeasonHuman:
    """Writes a deal in free text, waits for the court's restatement, seals it, then orders and says ready."""

    def __init__(self, api, gid, key):
        self.api, self.gid, self.h = api, gid, {"Authorization": f"Bearer {key}"}
        self.deal_id, self.sealed, self.patience = None, False, 20
        self.ready_after_seal = None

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
        if view["phase"] == "S1901M" and not self.sealed:
            if self.deal_id is None:
                self.deal_id = self.call("POST", "/messages", json={"to": "AUSTRIA", "text": DEAL})["id"]
                return "acted"
            restated = [m for m in self.call("GET", "/messages")["messages"]
                        if m["sender"] == "AUSTRIA" and m.get("reply_to") == self.deal_id]
            if not restated:
                self.patience -= 1
                assert self.patience > 0, "Austria never answered the letter"
                return "waiting"
            self.call("POST", "/messages", json={"to": "AUSTRIA", "reply_to": restated[0]["id"],
                                                 "content": {"kind": "answer", "answer": "accept"}})
            self.sealed = True
            self.ready_after_seal = self.call("GET", "")["ready"]
        legal = self.call("GET", "/orders/legal")
        holds = [next((o for o in opts if o.endswith((" H", " B", " D"))), opts[0]) for opts in legal["orders"].values()]
        if holds and not legal.get("builds_allowed"):
            self.call("PUT", "/orders", json={"orders": holds})
        self.call("POST", "/ready", json={"stage": "orders"})
        return "acted"

    def wait(self, seconds):
        pass


@pytest.fixture(scope="module")
def with_human(tmp_path_factory):
    engine, api = stack(tmp_path_factory.mktemp("seasons_human"))
    with engine, api:
        created = create(api, 1901)
        keys = created["seat_keys"]
        voice = ScriptedVoice(broken_for="nobody")
        courts = make_courts(api, created["game_id"], {s: k for s, k in keys.items() if s != HUMAN}, COURTS,
                             voice=voice, ear=ScriptedEar(), voice_to={HUMAN})
        human = SeasonHuman(api, created["game_id"], keys[HUMAN])
        run_in_turns({HUMAN: human, **courts}, max_rounds=300)
        yield api, created, human, voice


def test_a_free_text_deal_is_sealed_within_the_season_and_reopens_both_parties(with_human):
    api, created, human, _ = with_human
    assert human.sealed and observe(api, created, "")["status"] == "finished"
    assert "AUSTRIA" not in human.ready_after_seal and "ITALY" not in human.ready_after_seal


def test_the_model_writes_only_the_letters_a_person_reads(with_human):
    """Courts read each other's content, never the prose: only letters to the human go through the (slow) voice."""
    api, created, human, voice = with_human
    assert voice.calls and {c["to"] for c in voice.calls} == {HUMAN}
    to_courts = [m for m in observe(api, created, "/messages")["messages"] if m["sender"] != HUMAN and HUMAN not in m["to"]]
    assert to_courts and not any(m["text"].startswith("[voice") for m in to_courts)


def test_the_court_replans_and_keeps_the_sealed_deal(with_human):
    api, created, human, _ = with_human
    made = [c for c in human.call("GET", "/commitments")["commitments"] if c["term"]["by"] == "AUSTRIA"]
    assert made and made[0]["term"]["type"] == "non_aggression"
    assert [v["verdict"] for v in made[0]["verdicts"]] == ["kept"]
