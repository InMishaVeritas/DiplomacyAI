"""ADR-002 milestone 3: seven court AIs, no LLM, play the Step 1 scenario to its end on the real stack."""
import pytest
from fastapi.testclient import TestClient

from agents.runner import run_in_turns
from court.wiring import make_courts
from api.wiring import make_api_app
from engine.wiring import make_engine_app
from scenarios.courts import COURTS
from scenarios.step1 import game_body

ADMIN = "admin-test-key"
END = 1906


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("court_play")
    engine = TestClient(make_engine_app(tmp / "engine.db"), base_url="http://engine")
    api = TestClient(make_api_app(engine_client=engine, db_path=str(tmp / "api.db"), admin_key=ADMIN, tick_seconds=0))
    with engine, api:
        created = api.post("/v1/games", json=game_body(end_year=END, negotiation_rounds=2),
                           headers={"Authorization": f"Bearer {ADMIN}"}).json()
        courts = make_courts(api, created["game_id"], created["seat_keys"], COURTS)
        run_in_turns(courts, max_rounds=2000)
        yield api, created, courts, tmp


def get(api, created, path, **params):
    return api.get(f"/v1/games/{created['game_id']}{path}", params=params,
                   headers={"Authorization": f"Bearer {created['observer_key']}"}).json()


def test_the_game_runs_to_its_end_with_nobody_defaulting(played):
    api, created, _, _ = played
    assert get(api, created, "")["status"] == "finished"
    phases = get(api, created, "/phases")
    assert phases[0] == "S1901M" and phases[-1][1:5] == str(END + 1)
    for phase in [p for p in phases if p.endswith("M")][:-1]:
        defaulted = [s for s, o in get(api, created, f"/phases/{phase}/result")["orders"].items() if o["defaulted"]]
        alive = {s["seat"] for s in get(api, created, "")["seats"] if not s["eliminated"]}
        assert not set(defaulted) & alive, (phase, defaulted)


def test_diplomacy_happened_and_was_judged(played):
    api, created, _, _ = played
    letters = get(api, created, "/messages")["messages"]
    kinds = {m["content"]["kind"] for m in letters if m.get("content")}
    assert {"proposal", "answer"} <= kinds and all(m["text"] for m in letters)
    commitments = get(api, created, "/commitments")["commitments"]
    verdicts = [v["verdict"] for c in commitments for v in c["verdicts"]]
    assert commitments and "kept" in verdicts


def test_character_shows_the_liar_breaks_more_than_the_honest(played):
    api, created, _, _ = played
    broken = {}
    for c in get(api, created, "/commitments")["commitments"]:
        for v in c["verdicts"]:
            s = broken.setdefault(c["term"]["by"], [0, 0])
            s[0] += v["verdict"] == "broken"
            s[1] += v["verdict"] in ("kept", "broken")
    rate = {seat: b / n for seat, (b, n) in broken.items() if n}
    honest = [rate[s] for s in rate if COURTS[s]["word"] >= 0.6]
    assert rate.get("ITALY", 0) > 0 and rate["ITALY"] >= max(honest), rate


def test_the_map_moves(played):
    """Peace with everyone forever is not a game: someone grows, someone shrinks."""
    api, created, _, _ = played
    last = get(api, created, "/phases")[-2]
    centres = sorted(len(v) for v in get(api, created, f"/phases/{last}/result")["centres_after"].values())
    assert centres[-1] >= 7 and centres[0] <= 3, centres


def test_the_step1_report_runs_on_it(played, tmp_path):
    from analysis.export_run import export
    from step1 import ambitions as report
    api, created, _, _ = played
    export(api, created["game_id"], created["observer_key"], tmp_path)
    report.main(tmp_path)
    assert "| ITALY |" in (tmp_path / "step1_report.md").read_text()
