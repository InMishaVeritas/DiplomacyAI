"""ADR-002 milestone 5 on the real stack, with a scripted voice and ear in place of the model.

A human writes free text; the court reads it (ear), decides with its own rules, and restates the terms as its own
proposal; the human seals it with Accept, and only then does it bind. Every court letter goes through the voice,
and a court whose voice fails still sends its template."""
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
DEAL = "Swear you will not march on me, and I will keep my armies out of Trieste."
HELLO = "Greetings to the court of Russia. How fares your winter?"


class ScriptedEar:
    """Reads the deal letter as a true ear would; anything else proposes nothing."""

    def __init__(self):
        self.calls = []

    def read(self, text, sender, me, seats, places, phase):
        self.calls.append({"text": text, "sender": sender, "me": me, "seats": seats, "places": places, "phase": phase})
        if text != DEAL:
            return None
        return {"kind": "proposal", "phase": phase, "terms": [
            {"by": me, "type": "non_aggression", "toward": sender}, {"by": sender, "type": "keep_out", "provinces": ["TRI"]}]}


class ScriptedVoice:
    def __init__(self, broken_for: str):
        self.broken_for, self.calls = broken_for, []

    def write(self, persona, me, to, standing, gist):
        self.calls.append({"persona": persona, "me": me, "to": to, "standing": standing, "gist": gist})
        if me == self.broken_for:
            raise RuntimeError("model down")
        return f"[voice of {me}] {gist}"


class FreeTextHuman:
    def __init__(self, api, gid, key):
        self.api, self.gid, self.h = api, gid, {"Authorization": f"Bearer {key}"}
        self.deal_id = self.hello_id = None
        self.sealed = False

    def call(self, method, path, **kw):
        r = self.api.request(method, f"/v1/games/{self.gid}{path}", headers=self.h, **kw)
        assert r.status_code < 400, (path, r.status_code, r.text)
        return r.json() if r.content else None

    def step(self):
        game, view = self.call("GET", ""), self.call("GET", "/view")
        if game["status"] != "running":
            return "finished"
        if view["me"].get("ready") or view["stage"] not in ("negotiation", "orders"):
            return "waiting"
        if view["stage"] == "negotiation" and view["phase"] == "S1901M":
            if view["round"] == 1:
                self.deal_id = self.call("POST", "/messages", json={"to": "AUSTRIA", "text": DEAL})["id"]
                self.hello_id = self.call("POST", "/messages", json={"to": "RUSSIA", "text": HELLO})["id"]
            else:                                   # round 2: seal what Austria restated, as a player would with Accept
                for m in self.call("GET", "/messages")["messages"]:
                    if m["sender"] == "AUSTRIA" and m.get("reply_to") == self.deal_id and (m.get("content") or {}).get("kind") == "proposal":
                        self.call("POST", "/messages", json={"to": "AUSTRIA", "text": "Sealed.", "reply_to": m["id"],
                                                             "content": {"kind": "answer", "answer": "accept"}})
                        self.sealed = True
        if view["stage"] == "orders":
            legal = self.call("GET", "/orders/legal")
            holds = [next((o for o in opts if o.endswith((" H", " B", " D"))), opts[0]) for opts in legal["orders"].values()]
            if holds and not legal.get("builds_allowed"):
                self.call("PUT", "/orders", json={"orders": holds})
        self.call("POST", "/ready", json={"stage": view["stage"]} | ({"round": view["round"]} if view.get("round") else {}))
        return "acted"

    def wait(self, seconds):
        pass


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("free_text")
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    with engine, api:
        created = api.post("/v1/games", json=game_body(end_year=1901, negotiation_rounds=2),
                           headers={"Authorization": f"Bearer {ADMIN}"}).json()
        keys = created["seat_keys"]
        ear, voice = ScriptedEar(), ScriptedVoice(broken_for="FRANCE")
        courts = make_courts(api, created["game_id"], {s: k for s, k in keys.items() if s != HUMAN}, COURTS, voice=voice, ear=ear)
        human = FreeTextHuman(api, created["game_id"], keys[HUMAN])
        run_in_turns({HUMAN: human, **courts}, max_rounds=300)
        yield api, created, human, ear, voice, courts


def test_the_court_restates_a_free_text_deal_and_it_binds_only_once_sealed(played):
    api, created, human, ear, _, _ = played
    msgs = human.call("GET", "/messages")["messages"]
    restated = [m for m in msgs if m["sender"] == "AUSTRIA" and m.get("reply_to") == human.deal_id]
    assert len(restated) == 1 and restated[0]["content"]["kind"] == "proposal"
    assert restated[0]["text"].startswith("[voice of AUSTRIA]") and "seal" in restated[0]["text"].lower()
    assert human.sealed
    made = human.call("GET", "/commitments")["commitments"]
    deal = [c for c in made if c["proposal"] == str(restated[0]["id"])]
    assert {(c["term"]["by"], c["term"]["type"]) for c in deal} == {("AUSTRIA", "non_aggression"), ("ITALY", "keep_out")}


def test_the_ear_is_given_the_letter_the_seats_and_the_places_by_name(played):
    _, _, _, ear, _, _ = played
    deal = next(c for c in ear.calls if c["text"] == DEAL)
    assert deal["sender"] == "ITALY" and deal["me"] == "AUSTRIA" and deal["phase"] == "S1901M"
    assert "TURKEY" in deal["seats"] and deal["places"]["TRI"] == "Trieste"
    assert sum(c["text"] == DEAL for c in ear.calls) == 1                 # read once, though the court acts every round


def test_a_letter_with_no_deal_gets_a_reply_and_binds_nothing(played):
    _, _, human, _, _, _ = played
    msgs = human.call("GET", "/messages")["messages"]
    nod = [m for m in msgs if m["sender"] == "RUSSIA" and m.get("reply_to") == human.hello_id]
    assert len(nod) == 1 and nod[0].get("content") is None and "read your letter" in nod[0]["text"]


def test_the_voice_writes_every_letter_knows_the_persona_but_not_the_ambition(played):
    _, _, human, _, voice, _ = played
    austria = next(c for c in voice.calls if c["me"] == "AUSTRIA")
    assert "# Your character" in austria["persona"] and "secret" not in austria["persona"].lower()
    assert austria["standing"] in ("Ally", "Friendly", "Neutral", "Suspicious", "Enemy")


def test_a_failing_voice_falls_back_to_the_template(played):
    api, created, _, _, voice, courts = played
    h = {"Authorization": f"Bearer {created['observer_key']}"}
    sent = [m for m in api.get(f"/v1/games/{created['game_id']}/messages", headers=h).json()["messages"] if m["sender"] == "FRANCE"]
    assert any(c["me"] == "FRANCE" for c in voice.calls)
    assert sent and all(not m["text"].startswith("[voice") for m in sent)
    assert any(f.startswith("voice:") for f in courts["FRANCE"].failures)
