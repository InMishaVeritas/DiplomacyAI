"""The clock of a phase: negotiation rounds, then orders, then adjudication. Pure; time is passed in."""
from datetime import datetime, timedelta

import pytest

from api.domain.stages import AlreadyReady, Rules, WrongStage, advance, is_due, mark_ready, needs_warning, open_phase, unready

T0 = datetime(2026, 12, 10, 12, 0, 0)
SEATS = {"MILAN", "VIENNA"}


def rules(rounds=2, round_s=0, orders_s=0):
    return Rules(negotiation_rounds=rounds, negotiation_round_seconds=round_s, orders_seconds=orders_s)


def test_movement_phase_opens_on_negotiation_round_1():
    c = open_phase("S1901M", rules(), T0)
    assert (c.stage, c.round, c.deadline, c.ready) == ("negotiation", 1, None, frozenset())


def test_no_negotiation_when_rounds_is_zero_or_outside_movement():
    assert open_phase("S1901M", rules(rounds=0), T0).stage == "orders"
    assert open_phase("F1901R", rules(), T0).stage == "orders"
    assert open_phase("W1901A", rules(), T0).stage == "orders"


def test_deadline_is_set_from_the_rules():
    assert open_phase("S1901M", rules(round_s=60), T0).deadline == T0 + timedelta(seconds=60)
    assert open_phase("W1901A", rules(orders_s=90), T0).deadline == T0 + timedelta(seconds=90)


def test_stage_is_due_when_every_expected_seat_is_ready():
    c = open_phase("S1901M", rules(), T0)
    c = mark_ready(c, "MILAN", "negotiation", 1)
    assert not is_due(c, SEATS, T0)
    c = mark_ready(c, "VIENNA", "negotiation", 1)
    assert is_due(c, SEATS, T0)


def test_stage_is_due_at_its_deadline_whoever_is_ready():
    c = open_phase("S1901M", rules(round_s=60), T0)
    assert not is_due(c, SEATS, T0 + timedelta(seconds=59))
    assert is_due(c, SEATS, T0 + timedelta(seconds=60))


def test_no_deadline_and_nobody_expected_means_due_at_once():
    assert is_due(open_phase("F1901R", rules(), T0), set(), T0)


def test_ready_for_the_wrong_stage_or_round_is_refused():
    c = open_phase("S1901M", rules(), T0)
    with pytest.raises(WrongStage):
        mark_ready(c, "MILAN", "orders", None)
    with pytest.raises(WrongStage):
        mark_ready(c, "MILAN", "negotiation", 2)


def test_ready_twice_is_refused():
    c = mark_ready(open_phase("S1901M", rules(), T0), "MILAN", "negotiation", 1)
    with pytest.raises(AlreadyReady):
        mark_ready(c, "MILAN", "negotiation", 1)


def test_advance_through_rounds_then_orders_then_adjudication():
    r = rules(rounds=2, round_s=60, orders_s=120)
    c = mark_ready(open_phase("S1901M", r, T0), "MILAN", "negotiation", 1)
    c, step = advance(c, r, T0 + timedelta(seconds=10))
    assert (step, c.stage, c.round, c.ready, c.deadline) == ("round_started", "negotiation", 2, frozenset(), T0 + timedelta(seconds=70))
    c, step = advance(c, r, T0 + timedelta(seconds=20))
    assert (step, c.stage, c.round, c.deadline) == ("orders_started", "orders", None, T0 + timedelta(seconds=140))
    c, step = advance(c, r, T0 + timedelta(seconds=30))
    assert (step, c.stage) == ("adjudicate", "resolved")


def test_unready_takes_seats_back_out_of_the_ready_set():
    c = mark_ready(mark_ready(open_phase("S1901M", rules(), T0), "MILAN", "negotiation", 1), "VIENNA", "negotiation", 1)
    assert unready(c, {"MILAN", "PARIS"}).ready == frozenset({"VIENNA"})


def test_advance_a_resolved_phase_is_an_error():
    c = open_phase("W1901A", rules(), T0)
    c, _ = advance(c, rules(), T0)
    with pytest.raises(WrongStage):
        advance(c, rules(), T0)


def test_one_warning_before_the_deadline():
    c = open_phase("S1901M", rules(round_s=100), T0)
    assert not needs_warning(c, T0 + timedelta(seconds=50), window_seconds=30)
    assert needs_warning(c, T0 + timedelta(seconds=75), window_seconds=30)
    c = c.warned()
    assert not needs_warning(c, T0 + timedelta(seconds=80), window_seconds=30)
    assert not needs_warning(open_phase("S1901M", rules(), T0), T0, window_seconds=30)   # no deadline, no warning
