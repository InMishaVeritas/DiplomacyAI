"""Structured diplomacy through the service: proposals, answers, commitments, verdicts, simulation (ADR-002)."""
import pytest

from api.adapters.sqlite_store import SqliteStore
from api.domain.rights import Forbidden, Principal
from api.service import GameService, InvalidRequest, OrdersRefused
from api.tests.fakes import FakeEngine
from api.tests.test_service import ADMIN, Clock

SEATS = [{"seat": s, "power": s} for s in ("ITALY", "AUSTRIA", "FRANCE")]
KEEP_OUT = {"by": "ITALY", "type": "keep_out", "provinces": ["TYR"]}
SUPPORT = {"by": "AUSTRIA", "type": "support_hold", "target": "VEN"}
ALLIANCE = {"by": "ITALY", "type": "alliance", "toward": "AUSTRIA", "against": "FRANCE"}


@pytest.fixture
def engine():
    return FakeEngine()


@pytest.fixture
def game(engine):
    svc = GameService(engine=engine, store=SqliteStore(":memory:"), now=Clock())
    created = svc.create_game(ADMIN, {"map": "standard", "seats": SEATS, "rules": {"negotiation_rounds": 1}})
    gid = created["game_id"]
    seat = {s: svc.authenticate(k) for s, k in created["seat_keys"].items()}
    return svc, gid, seat, svc.authenticate(created["observer_key"])


def propose(svc, gid, seat, terms, to="AUSTRIA", **extra):
    return svc.send_message(seat["ITALY"], gid, {"to": to, "content": {"kind": "proposal", "terms": terms, **extra}})


def answer(svc, gid, p, msg, verdict="accept"):
    return svc.send_message(p, gid, {"to": msg["sender"], "content": {"kind": "answer", "answer": verdict}, "reply_to": msg["id"]})


def ready_all(svc, gid, seat, stage, round=None):
    for p in seat.values():
        svc.ready(p, gid, stage, round)


def test_structured_content_travels_with_or_without_text(game):
    svc, gid, seat, _ = game
    sent = propose(svc, gid, seat, [KEEP_OUT, SUPPORT])
    assert sent["text"] == "" and sent["content"]["kind"] == "proposal"
    got = svc.messages(seat["AUSTRIA"], gid, None, {})["messages"][0]
    assert got["content"]["terms"] == [KEEP_OUT, SUPPORT]
    with pytest.raises(InvalidRequest):
        svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA"})                     # neither text nor content
    with pytest.raises(InvalidRequest, match="FRANCE"):
        propose(svc, gid, seat, [{"by": "FRANCE", "type": "hold", "unit": "PAR"}])  # binds a third party


def test_acceptance_creates_commitments_seen_by_the_parties_only(game):
    svc, gid, seat, obs = game
    msg = propose(svc, gid, seat, [KEEP_OUT, SUPPORT])
    answer(svc, gid, seat["AUSTRIA"], msg)
    mine = svc.commitments(seat["ITALY"], gid, None, {})["commitments"]
    assert [(c["term"]["by"], c["parties"], c["accepted_by"], c["proposal"]) for c in mine] == [
        ("ITALY", ["ITALY", "AUSTRIA"], "AUSTRIA", msg["id"]), ("AUSTRIA", ["ITALY", "AUSTRIA"], "AUSTRIA", msg["id"])]
    assert svc.commitments(seat["AUSTRIA"], gid, None, {})["commitments"] == mine
    assert svc.commitments(seat["FRANCE"], gid, None, {})["commitments"] == []
    assert len(svc.commitments(obs, gid, None, {})["commitments"]) == 2
    made = [e for e in svc.events(seat["ITALY"], gid)["events"] if e["type"] == "commitment_made"]
    assert len(made) == 2 and not [e for e in svc.events(seat["FRANCE"], gid)["events"] if e["type"] == "commitment_made"]


def test_refusal_binds_nothing(game):
    svc, gid, seat, obs = game
    answer(svc, gid, seat["AUSTRIA"], propose(svc, gid, seat, [KEEP_OUT]), "refuse")
    assert svc.commitments(obs, gid, None, {})["commitments"] == []


@pytest.mark.parametrize("who, why", [("ITALY", "own"), ("FRANCE", "not sent to")])
def test_only_a_recipient_can_answer(game, who, why):
    svc, gid, seat, _ = game
    msg = propose(svc, gid, seat, [KEEP_OUT])
    with pytest.raises(InvalidRequest, match=why):
        svc.send_message(seat[who], gid, {"to": "ITALY" if who != "ITALY" else "AUSTRIA",
                                          "content": {"kind": "answer", "answer": "accept"}, "reply_to": msg["id"]})


def test_a_proposal_is_answered_once_per_seat(game):
    svc, gid, seat, _ = game
    msg = propose(svc, gid, seat, [KEEP_OUT])
    answer(svc, gid, seat["AUSTRIA"], msg)
    with pytest.raises(InvalidRequest, match="already"):
        answer(svc, gid, seat["AUSTRIA"], msg, "refuse")


def test_an_answer_needs_a_proposal(game):
    svc, gid, seat, _ = game
    plain = svc.send_message(seat["ITALY"], gid, {"to": "AUSTRIA", "text": "hello"})
    with pytest.raises(InvalidRequest, match="proposal"):
        answer(svc, gid, seat["AUSTRIA"], plain)


def test_a_public_proposal_binds_each_seat_that_accepts(game):
    svc, gid, seat, obs = game
    msg = propose(svc, gid, seat, [{"by": "ITALY", "type": "non_aggression", "toward": "AUSTRIA"}], to="ALL")
    answer(svc, gid, seat["AUSTRIA"], msg)
    answer(svc, gid, seat["FRANCE"], msg)
    assert sorted(c["accepted_by"] for c in svc.commitments(obs, gid, None, {})["commitments"]) == ["AUSTRIA", "FRANCE"]


def test_commitments_are_judged_after_each_movement_phase_they_cover(game, engine):
    svc, gid, seat, _ = game
    engine.broken_types = {"keep_out"}
    answer(svc, gid, seat["AUSTRIA"], propose(svc, gid, seat, [KEEP_OUT, SUPPORT, ALLIANCE], until="F1901M"))
    ready_all(svc, gid, seat, "negotiation", 1)
    ready_all(svc, gid, seat, "orders")                       # S1901M resolved
    assert engine.judged == [("S1901M", ["1", "2"])]          # the alliance is recorded, never judged
    verdicts = {c["term"]["type"]: c["verdicts"] for c in svc.commitments(seat["ITALY"], gid, None, {})["commitments"]}
    assert verdicts == {"keep_out": [{"phase": "S1901M", "verdict": "broken"}], "support_hold": [{"phase": "S1901M", "verdict": "kept"}],
                        "alliance": []}
    judged = [e for e in svc.events(seat["AUSTRIA"], gid)["events"] if e["type"] == "commitment_judged"]
    assert [(e["commitment_id"], e["verdict"]) for e in judged] == [("1", "broken"), ("2", "kept")]
    ready_all(svc, gid, seat, "negotiation", 1)
    ready_all(svc, gid, seat, "orders")                       # F1901M resolved: still covered
    ready_all(svc, gid, seat, "orders")                       # W1901A: not a movement phase, and past `until`
    assert engine.judged == [("S1901M", ["1", "2"]), ("F1901M", ["1", "2"])]


def test_simulation_is_open_to_seats_and_observers(game):
    svc, gid, seat, obs = game
    result = svc.simulate(seat["FRANCE"], gid, {"ITALY": ["A VEN - TYR"]})
    assert result["phase"] == "S1901M"
    assert svc.simulate(obs, gid, {})["phase"] == "S1901M"
    with pytest.raises(OrdersRefused) as refused:
        svc.simulate(seat["FRANCE"], gid, {"ITALY": ["A VEN - BAD"]})
    assert refused.value.check["ITALY"]["valid"] is False
    with pytest.raises(Forbidden):
        svc.simulate(Principal(role="seat", game_id="another-game", seat="ITALY"), gid, {})
