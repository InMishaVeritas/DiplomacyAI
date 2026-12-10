"""Seasons as the only unit of play (negotiation_rounds 0): in Spring 1901 you talk and order in one stage, say ready
once, and the season resolves when every seat is ready. A sealed deal reopens its parties' orders."""
import pytest

from api.adapters.sqlite_store import SqliteStore
from api.service import GameService, WrongStage
from api.tests.fakes import FakeEngine
from api.tests.test_service import ADMIN, Clock

SEATS = [{"seat": s, "power": s} for s in ("ITALY", "AUSTRIA", "FRANCE")]
PEACE = {"kind": "proposal", "terms": [{"by": "AUSTRIA", "type": "non_aggression", "toward": "ITALY"}]}


@pytest.fixture
def game():
    svc = GameService(engine=FakeEngine(), store=SqliteStore(":memory:"), now=Clock())
    created = svc.create_game(ADMIN, {"map": "standard", "seats": SEATS, "rules": {"negotiation_rounds": 0}})
    gid = created["game_id"]
    return svc, gid, {s: svc.authenticate(k) for s, k in created["seat_keys"].items()}


def test_a_season_is_one_stage_where_seats_talk_and_order(game):
    svc, gid, seat = game
    g = svc.game(seat["ITALY"], gid)
    assert (g["phase"], g["stage"], g["round"]) == ("S1901M", "orders", None)
    sent = svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA", "text": "Peace?"})
    assert sent["round"] is None
    svc.submit(seat["ITALY"], gid, ["A ROM H"])
    for p in seat.values():
        svc.ready(p, gid, "orders", None)
    assert svc.game(seat["ITALY"], gid)["phase"] != "S1901M"


def test_who_is_ready_is_public(game):
    svc, gid, seat = game
    svc.ready(seat["FRANCE"], gid, "orders", None)
    assert svc.game(seat["ITALY"], gid)["ready"] == ["FRANCE"]


def test_saying_ready_wakes_the_others(game):
    """A court waiting on someone's answer stops waiting when that seat is ready: it must hear of it at once."""
    svc, gid, seat = game
    svc.ready(seat["FRANCE"], gid, "orders", None)
    seen = [e for e in svc.events(seat["ITALY"], gid)["events"] if e["type"] == "seat_ready"]
    assert [e["seat"] for e in seen] == ["FRANCE"]


def test_sealing_a_deal_reopens_the_orders_of_both_parties_only(game):
    svc, gid, seat = game
    offer = svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA", "text": "Swear peace.", "content": PEACE})
    for s in ("ITALY", "FRANCE"):
        svc.ready(seat[s], gid, "orders", None)
    svc.send_message(seat["AUSTRIA"], gid, {"to": "ITALY", "reply_to": offer["id"], "content": {"kind": "answer", "answer": "accept"}})
    assert svc.game(seat["ITALY"], gid)["ready"] == ["FRANCE"]
    assert svc.view(seat["ITALY"], gid, None)["me"]["ready"] is False


def test_with_rounds_a_deal_reopens_nothing_since_orders_come_after_the_talks():
    svc = GameService(engine=FakeEngine(), store=SqliteStore(":memory:"), now=Clock())
    created = svc.create_game(ADMIN, {"map": "standard", "seats": SEATS, "rules": {"negotiation_rounds": 2}})
    gid, seat = created["game_id"], {s: svc.authenticate(k) for s, k in created["seat_keys"].items()}
    offer = svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA", "text": "Swear peace.", "content": PEACE})
    svc.ready(seat["ITALY"], gid, "negotiation", 1)
    svc.send_message(seat["AUSTRIA"], gid, {"to": "ITALY", "reply_to": offer["id"], "content": {"kind": "answer", "answer": "accept"}})
    assert svc.game(seat["ITALY"], gid)["ready"] == ["ITALY"]


def test_a_refusal_reopens_nothing(game):
    svc, gid, seat = game
    offer = svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA", "text": "Swear peace.", "content": PEACE})
    svc.ready(seat["ITALY"], gid, "orders", None)
    svc.send_message(seat["AUSTRIA"], gid, {"to": "ITALY", "reply_to": offer["id"], "content": {"kind": "answer", "answer": "refuse"}})
    assert svc.game(seat["ITALY"], gid)["ready"] == ["ITALY"]


def test_orders_and_ready_meant_for_a_past_season_are_refused(game):
    """A seat that planned in Spring must not order or say ready in Autumn: the season it names must be the current one."""
    svc, gid, seat = game
    svc.submit(seat["ITALY"], gid, ["A ROM H"], phase="S1901M")
    for p in seat.values():
        svc.ready(p, gid, "orders", None, phase="S1901M")
    assert svc.game(seat["ITALY"], gid)["phase"] != "S1901M"
    with pytest.raises(WrongStage):
        svc.submit(seat["ITALY"], gid, ["A ROM H"], phase="S1901M")
    with pytest.raises(WrongStage):
        svc.ready(seat["ITALY"], gid, "orders", None, phase="S1901M")
    assert svc.game(seat["ITALY"], gid)["ready"] == []


def test_negotiation_ready_is_refused_in_a_season(game):
    svc, gid, seat = game
    with pytest.raises(WrongStage):
        svc.ready(seat["ITALY"], gid, "negotiation", 1)
