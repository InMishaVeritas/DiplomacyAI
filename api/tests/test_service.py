"""The API service: rights, the clock of each phase, messages, notes, events, results, end of game, forks."""
from datetime import datetime, timedelta

import pytest

from api.adapters.sqlite_store import SqliteStore
from api.domain.rights import Forbidden, Principal
from api.service import AlreadyReady, GameFinished, GameService, InvalidRequest, NotFound, OrdersRefused, WrongStage
from api.tests.fakes import FakeEngine

T0 = datetime(2026, 12, 10, 12, 0, 0)
ADMIN = Principal(role="admin")
LIBERTY = {"kind": "Liberty", "text": "Free your house.", "full": {"type": "hold_all", "provinces": ["TUN"]}}
SEATS = [{"seat": "MILAN", "power": "ITALY", "briefing": "Sworn to Austria.", "ambition": LIBERTY},
         {"seat": "VIENNA", "power": "AUSTRIA"}]


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t

    def tick(self, seconds):
        self.t += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def engine():
    return FakeEngine()


@pytest.fixture
def svc(engine, clock):
    return GameService(engine=engine, store=SqliteStore(":memory:"), now=clock)


def new_game(svc, rules=None, **kw):
    created = svc.create_game(ADMIN, {"map": "standard", "seats": SEATS, "public_briefing": "Italy is Austria's vassal.",
                                      "rules": rules or {"negotiation_rounds": 2}, "label": "t", **kw})
    gid = created["game_id"]
    seat = {s: svc.authenticate(k) for s, k in created["seat_keys"].items()}
    return gid, seat, svc.authenticate(created["observer_key"])


def ready_all(svc, gid, seat, stage, round=None):
    for p in seat.values():
        svc.ready(p, gid, stage, round)


# --- creation and keys ------------------------------------------------------------

def test_only_the_admin_creates_games(svc):
    with pytest.raises(Forbidden):
        svc.create_game(Principal(role="observer", game_id="x"), {"map": "standard", "seats": SEATS})


def test_keys_identify_seat_and_observer(svc):
    gid, seat, obs = new_game(svc)
    assert seat["MILAN"] == Principal(role="seat", game_id=gid, seat="MILAN")
    assert obs == Principal(role="observer", game_id=gid)
    with pytest.raises(Forbidden):
        svc.authenticate("not-a-key")


def test_an_engine_refusal_is_an_invalid_request(svc):
    with pytest.raises(InvalidRequest):
        svc.create_game(ADMIN, {"map": "standard", "seats": [{"seat": "X", "power": "ATLANTIS"}]})


def test_a_new_game_opens_negotiation_round_1(svc):
    gid, seat, _ = new_game(svc)
    g = svc.game(seat["MILAN"], gid)
    assert (g["phase"], g["stage"], g["round"], g["status"]) == ("S1901M", "negotiation", 1, "running")
    assert [e["type"] for e in svc.events(seat["MILAN"], gid)["events"]] == ["phase_started"]


# --- view -----------------------------------------------------------------------------

def test_view_adds_the_clock_to_the_engine_view(svc):
    gid, seat, obs = new_game(svc)
    v = svc.view(seat["MILAN"], gid, None)
    assert (v["stage"], v["round"], v["me"]["ready"], v["me"]["briefing"]) == ("negotiation", 1, False, "Sworn to Austria.")
    assert svc.view(obs, gid, "VIENNA")["seat"] == "VIENNA"
    with pytest.raises(Forbidden):
        svc.view(seat["MILAN"], gid, "VIENNA")


# --- messages -------------------------------------------------------------------------

def test_messages_reach_only_their_recipients(svc):
    gid, seat, obs = new_game(svc)
    svc.send_message(seat["MILAN"], gid, {"to": "VIENNA", "text": "I remain your loyal vassal."})
    svc.send_message(seat["VIENNA"], gid, {"to": "ALL", "text": "Peace in the Adriatic."})
    assert [m["text"] for m in svc.messages(seat["VIENNA"], gid, None, {})["messages"]] == ["I remain your loyal vassal.", "Peace in the Adriatic."]
    assert len(svc.messages(obs, gid, None, {})["messages"]) == 2
    m = svc.messages(seat["MILAN"], gid, None, {})["messages"][0]
    assert (m["sender"], m["to"], m["phase"], m["round"]) == ("MILAN", ["VIENNA"], "S1901M", 1)


def test_message_events_and_unread_count(svc):
    gid, seat, _ = new_game(svc)
    svc.send_message(seat["MILAN"], gid, {"to": ["VIENNA"], "text": "hello"})
    assert "message_received" in [e["type"] for e in svc.events(seat["VIENNA"], gid)["events"]]
    assert "message_received" not in [e["type"] for e in svc.events(seat["MILAN"], gid)["events"]]
    assert svc.view(seat["VIENNA"], gid, None)["unread_messages"] == 1
    svc.messages(seat["VIENNA"], gid, None, {})
    assert svc.view(seat["VIENNA"], gid, None)["unread_messages"] == 0


def test_with_rounds_messages_only_during_negotiation_and_to_seats_that_exist(svc):
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 1})
    svc.ready(seat["MILAN"], gid, "negotiation", 1)
    svc.ready(seat["VIENNA"], gid, "negotiation", 1)
    assert svc.game(seat["MILAN"], gid)["stage"] == "orders"
    with pytest.raises(WrongStage):
        svc.send_message(seat["MILAN"], gid, {"to": "VIENNA", "text": "too late"})
    gid, seat, _ = new_game(svc)
    with pytest.raises(InvalidRequest):
        svc.send_message(seat["MILAN"], gid, {"to": "PARIS", "text": "?"})


def test_conversation_filter(svc):
    gid, seat, _ = new_game(svc, seats=SEATS + [{"seat": "PARIS", "power": "FRANCE"}])
    svc.send_message(seat["MILAN"], gid, {"to": "VIENNA", "text": "a"})
    svc.send_message(seat["MILAN"], gid, {"to": "PARIS", "text": "b"})
    assert [m["text"] for m in svc.messages(seat["MILAN"], gid, None, {"with": "PARIS"})["messages"]] == ["b"]


# --- the clock of a phase -----------------------------------------------------------------

def test_rounds_then_orders_then_adjudication(svc, engine):
    gid, seat, _ = new_game(svc)
    ready_all(svc, gid, seat, "negotiation", 1)
    assert svc.game(seat["MILAN"], gid)["round"] == 2
    ready_all(svc, gid, seat, "negotiation", 2)
    assert svc.game(seat["MILAN"], gid)["stage"] == "orders"
    svc.submit(seat["MILAN"], gid, ["A VEN - TRI"])
    ready_all(svc, gid, seat, "orders")
    assert engine.adjudicated == [("e1", "S1901M")]
    g = svc.game(seat["MILAN"], gid)
    assert (g["phase"], g["stage"], g["round"]) == ("F1901M", "negotiation", 1)
    types = [e["type"] for e in svc.events(seat["VIENNA"], gid)["events"] if e["type"] != "seat_ready"]
    assert types == ["phase_started", "round_started", "stage_changed", "phase_resolved", "phase_started"]


def test_results_are_kept_per_phase_and_say_who_defaulted(svc):
    gid, seat, obs = new_game(svc, rules={"negotiation_rounds": 0})
    svc.submit(seat["MILAN"], gid, ["A VEN - TRI"])
    ready_all(svc, gid, seat, "orders")
    r = svc.result(obs, gid, "S1901M")
    assert (r["orders"]["MILAN"]["defaulted"], r["orders"]["VIENNA"]["defaulted"]) == (False, True)
    assert svc.phases(obs, gid) == ["S1901M", "F1901M"]
    with pytest.raises(NotFound):
        svc.result(obs, gid, "F1901M")


def test_ready_twice_or_for_another_stage_is_refused(svc):
    gid, seat, _ = new_game(svc)
    svc.ready(seat["MILAN"], gid, "negotiation", 1)
    with pytest.raises(AlreadyReady):
        svc.ready(seat["MILAN"], gid, "negotiation", 1)
    with pytest.raises(WrongStage):
        svc.ready(seat["VIENNA"], gid, "orders", None)


def test_refused_orders_store_nothing(svc):
    gid, seat, _ = new_game(svc)
    svc.submit(seat["MILAN"], gid, ["A ROM - APU"])
    with pytest.raises(OrdersRefused) as refused:
        svc.submit(seat["MILAN"], gid, ["A ROM - BAD"])
    assert refused.value.check["valid"] is False
    assert svc.orders(seat["MILAN"], gid, None)["orders"] == ["A ROM - APU"]


def test_a_stage_where_nobody_has_anything_to_do_passes_by_itself(engine, clock):
    engine = FakeEngine(has_orders={"F1901M": {"MILAN": False, "VIENNA": False}})
    svc = GameService(engine=engine, store=SqliteStore(":memory:"), now=clock)
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 0})
    ready_all(svc, gid, seat, "orders")          # S1901M resolved; F1901M has nothing to order
    assert svc.game(seat["MILAN"], gid)["phase"] == "W1901A"


def test_deadlines_close_stages_whoever_is_ready(svc, clock):
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 1, "deadlines": {"negotiation_round": 60, "orders": 60}})
    clock.tick(45)
    svc.tick()
    assert [e["type"] for e in svc.events(seat["MILAN"], gid)["events"]][-1] == "deadline_soon"
    clock.tick(15)
    svc.tick()
    assert svc.game(seat["MILAN"], gid)["stage"] == "orders"
    clock.tick(60)
    svc.tick()
    assert svc.game(seat["MILAN"], gid)["phase"] == "F1901M"
    types = [e["type"] for e in svc.events(seat["MILAN"], gid)["events"]]
    assert types.count("deadline_soon") == 1


def test_admin_closes_a_stage(svc):
    gid, seat, _ = new_game(svc)
    svc.close_stage(ADMIN, gid)
    assert svc.game(seat["MILAN"], gid)["round"] == 2
    with pytest.raises(Forbidden):
        svc.close_stage(seat["MILAN"], gid)


# --- end of game ---------------------------------------------------------------------

def test_game_ends_after_max_year_and_reveals_notes(svc):
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 0, "max_year": 1901})
    svc.write_note(seat["MILAN"], gid, {"kind": "diary", "text": "I will betray Austria."})
    with pytest.raises(Forbidden):
        svc.notes(seat["VIENNA"], gid, "MILAN")
    for _ in range(3):                           # S1901M, F1901M, W1901A
        ready_all(svc, gid, seat, "orders")
    g = svc.game(seat["MILAN"], gid)
    assert g["status"] == "finished"
    assert svc.events(seat["MILAN"], gid)["events"][-1]["type"] == "game_finished"
    assert [n["text"] for n in svc.notes(seat["VIENNA"], gid, "MILAN")["notes"]] == ["I will betray Austria."]
    with pytest.raises(GameFinished):
        svc.submit(seat["MILAN"], gid, ["A ROM H"])


def test_game_ends_on_victory(engine, clock):
    engine = FakeEngine(centres={"F1901M": {"ITALY": [f"C{i}" for i in range(18)]}})
    svc = GameService(engine=engine, store=SqliteStore(":memory:"), now=clock)
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 0})
    ready_all(svc, gid, seat, "orders")
    assert svc.game(seat["MILAN"], gid)["status"] == "finished"


# --- reading -------------------------------------------------------------------------

def test_events_after_a_cursor(svc):
    gid, seat, _ = new_game(svc)
    first = svc.events(seat["MILAN"], gid)
    svc.ready(seat["MILAN"], gid, "negotiation", 1)
    svc.ready(seat["VIENNA"], gid, "negotiation", 1)
    newer = svc.events(seat["MILAN"], gid, after=first["cursor"])
    assert [e["type"] for e in newer["events"]] == ["seat_ready", "seat_ready", "round_started"]
    assert [e.get("seat") for e in newer["events"]] == ["MILAN", "VIENNA", None]


def test_acts_drop_empty_fields(svc):
    gid, seat, _ = new_game(svc)
    act = svc.acts(seat["MILAN"], gid, {})["acts"][0]
    assert "beneficiary" not in act and act["type"] == "attacked_unit"


def test_ambitions_carry_the_conditions_and_the_grades(svc):
    gid, seat, obs = new_game(svc)
    mine = svc.ambitions(seat["MILAN"], gid, None)
    assert mine == [{"seat": "MILAN", "ambition": LIBERTY, "grades": [{"year": 1901, "grade": "partial"}]}]
    assert svc.ambitions(seat["VIENNA"], gid, None) == []
    assert [a["seat"] for a in svc.ambitions(obs, gid, None)] == ["MILAN"]


def test_call_log_is_for_observers(svc):
    gid, seat, obs = new_game(svc)
    svc.record_call(gid, seat["MILAN"], "GET", f"/v1/games/{gid}/view", None, 200, {"ok": True})
    assert svc.log(obs, gid)["entries"][0]["path"] == f"/v1/games/{gid}/view"
    with pytest.raises(Forbidden):
        svc.log(seat["MILAN"], gid)


# --- forks ---------------------------------------------------------------------------

def test_fork_gives_a_new_game_with_new_keys(svc):
    gid, seat, _ = new_game(svc, rules={"negotiation_rounds": 0})
    ready_all(svc, gid, seat, "orders")
    forked = svc.fork(ADMIN, gid, {"from_phase": "S1901M"})
    assert forked["game_id"] != gid and set(forked["seat_keys"]) == {"MILAN", "VIENNA"}
    p = svc.authenticate(forked["seat_keys"]["MILAN"])
    g = svc.game(p, forked["game_id"])
    assert (g["phase"], g["forked_from"]) == ("S1901M", {"game_id": gid, "phase": "S1901M"})
    with pytest.raises(Forbidden):
        svc.game(seat["MILAN"], forked["game_id"])        # old keys do not open the fork
