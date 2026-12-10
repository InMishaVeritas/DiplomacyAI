"""The engine's internal HTTP interface. Only the API service calls it."""
import pytest
from fastapi.testclient import TestClient

from engine.wiring import make_engine_app

SEATS = [{"seat": "MILAN", "power": "ITALY", "briefing": "Sworn to Austria."}, {"seat": "VIENNA", "power": "AUSTRIA"}]
P = "/internal/v1"


@pytest.fixture
def db(tmp_path):
    return tmp_path / "engine.db"


@pytest.fixture
def client(db):
    return TestClient(make_engine_app(db))


@pytest.fixture
def gid(client):
    r = client.post(f"{P}/games", json={"map": "standard", "seats": SEATS, "public_briefing": "Italy is Austria's vassal."})
    assert r.status_code == 201
    return r.json()["game_id"]


def test_view(client, gid):
    v = client.get(f"{P}/games/{gid}/seats/MILAN/view").json()
    assert (v["phase"], v["me"]["power"], v["me"]["briefing"]) == ("S1901M", "ITALY", "Sworn to Austria.")
    assert v["board"]["AUSTRIA"]["observed_at"] == "S1901M"


def test_status_lists_seats_and_who_has_something_to_order(client, gid):
    s = client.get(f"{P}/games/{gid}/status").json()
    assert s["phase"] == "S1901M"
    assert {x["seat"]: x["has_orders"] for x in s["seats"]} == {"MILAN": True, "VIENNA": True}
    assert sorted(s["centres"]["ITALY"]) == ["NAP", "ROM", "VEN"]


def test_check_and_submit(client, gid):
    c = client.post(f"{P}/games/{gid}/seats/MILAN/check", json={"orders": ["A ROM - TUN"]}).json()
    assert c["valid"] is False and c["verdicts"][0]["code"] == "NO_CONVOY_PATH"
    bad = client.put(f"{P}/games/{gid}/seats/MILAN/orders", json={"orders": ["A ROM - TUN"]})
    assert bad.status_code == 422 and bad.json()["valid"] is False
    ok = client.put(f"{P}/games/{gid}/seats/MILAN/orders", json={"orders": ["a rom-apu"]})
    assert ok.status_code == 200
    assert client.get(f"{P}/games/{gid}/seats/MILAN/orders").json() == {"orders": ["A ROM - APU"]}


def test_legal_orders(client, gid):
    assert "A ROM - APU" in client.get(f"{P}/games/{gid}/seats/MILAN/legal").json()["ROM"]


def test_adjudicate_returns_the_result_and_acts_follow(client, gid):
    client.put(f"{P}/games/{gid}/seats/MILAN/orders", json={"orders": ["A VEN - TRI"]})
    r = client.post(f"{P}/games/{gid}/adjudicate").json()
    assert r["phase"] == "S1901M" and r["orders"]["VIENNA"]["defaulted"] is True
    assert client.get(f"{P}/games/{gid}/status").json()["phase"] == "F1901M"
    assert [a["type"] for a in client.get(f"{P}/games/{gid}/acts").json()] == ["attacked_unit"]


def test_ambition_absent(client, gid):
    assert client.get(f"{P}/games/{gid}/seats/VIENNA/ambition").json() is None


def test_fork(client, gid):
    client.post(f"{P}/games/{gid}/adjudicate")
    r = client.post(f"{P}/games/{gid}/fork", json={"phase": "S1901M"})
    assert r.status_code == 201
    assert client.get(f"{P}/games/{r.json()['game_id']}/status").json()["phase"] == "S1901M"
    assert client.get(f"{P}/games/{gid}/phases").json() == ["S1901M", "F1901M"]


def test_errors(client, gid):
    assert client.get(f"{P}/games/nope/status").json()["code"] == "NOT_FOUND"
    r = client.get(f"{P}/games/{gid}/seats/PARIS/view")
    assert (r.status_code, r.json()["code"]) == (404, "UNKNOWN_SEAT")
    r = client.post(f"{P}/games", json={"map": "standard", "seats": [{"seat": "X", "power": "ATLANTIS"}]})
    assert (r.status_code, r.json()["code"]) == (400, "INVALID_REQUEST")
    r = client.post(f"{P}/games/{gid}/fork", json={"phase": "S1950M"})
    assert r.status_code == 404


def test_games_survive_a_restart(db, client, gid):
    client.put(f"{P}/games/{gid}/seats/MILAN/orders", json={"orders": ["A ROM - APU"]})
    restarted = TestClient(make_engine_app(db))
    assert restarted.get(f"{P}/games/{gid}/seats/MILAN/orders").json() == {"orders": ["A ROM - APU"]}


def test_map_description(client):
    m = client.get(f"{P}/maps/standard").json()
    rom = next(p for p in m["provinces"] if p["id"] == "ROM")
    assert rom["supply_centre"] is True and rom["kind"] == "coast"
    assert "APU" in rom["army_adjacent"] and "TUS" in rom["fleet_adjacent"]
    assert {"power": "ITALY", "home_centres": ["NAP", "ROM", "VEN"]} in m["powers"]


def test_concurrent_submissions_are_all_kept(tmp_path, monkeypatch):
    """Seats submit at the same moment; none of their orders may be lost (each request loads and saves the game)."""
    import threading
    import time

    from engine.adapters.sqlite_repository import SqliteGameRepository
    slow_get = SqliteGameRepository.get

    def get(self, game_id):
        engine = slow_get(self, game_id)
        time.sleep(0.02)                     # widen the window between load and save
        return engine
    monkeypatch.setattr(SqliteGameRepository, "get", get)
    client = TestClient(make_engine_app(tmp_path / "race.db"))
    powers = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]
    gid = client.post(f"{P}/games", json={"seats": [{"seat": p, "power": p} for p in powers]}).json()["game_id"]
    units = {p: client.get(f"{P}/games/{gid}/seats/{p}/view").json()["me"]["units"] for p in powers}
    threads = [threading.Thread(target=client.put, args=(f"{P}/games/{gid}/seats/{p}/orders",),
                                kwargs={"json": {"orders": [f"{units[p][0]} H"]}}) for p in powers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    kept = {p: client.get(f"{P}/games/{gid}/seats/{p}/orders").json()["orders"] for p in powers}
    assert kept == {p: [f"{units[p][0]} H"] for p in powers}


def test_judge_and_simulate(client, gid):
    client.put(f"{P}/games/{gid}/seats/MILAN/orders", json={"orders": ["A VEN - TYR"]})
    client.post(f"{P}/games/{gid}/adjudicate")
    term = {"by": "MILAN", "type": "keep_out", "provinces": ["TYR"]}
    r = client.post(f"{P}/games/{gid}/judge", json={"phase": "S1901M", "commitments": [{"id": "1", "term": term, "toward": "VIENNA"}]})
    assert r.json() == {"verdicts": [{"id": "1", "verdict": "broken"}]}
    assert client.post(f"{P}/games/{gid}/judge", json={"phase": "F1901M", "commitments": []}).status_code == 404

    sim = client.post(f"{P}/games/{gid}/simulate", json={"orders": {"MILAN": ["A TYR - MUN"]}})
    assert sim.status_code == 200 and sim.json()["phase"] == "F1901M"
    assert client.get(f"{P}/games/{gid}/status").json()["phase"] == "F1901M"
    bad = client.post(f"{P}/games/{gid}/simulate", json={"orders": {"VIENNA": ["A VIE - ROM"]}})
    assert bad.status_code == 422 and bad.json()["VIENNA"]["valid"] is False
