"""The engine service: what the API service calls. Seats in, seats out; powers stay inside."""
import pytest

from engine.domain.ambitions import InvalidCondition
from engine.rules_engine import SubmitRefused, UnknownSeat
from engine.wiring import engine_from_dict, new_engine

LIBERTY = {"kind": "Liberty", "text": "Free your house.",
           "full": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]},
                                                     {"type": "centres_vs", "other": "AUSTRIA", "op": ">="}]},
           "partial": {"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]}}

SEATS = [{"seat": "MILAN", "power": "ITALY", "briefing": "You are sworn to Austria.", "ambition": LIBERTY},
         {"seat": "VIENNA", "power": "AUSTRIA"}]


@pytest.fixture
def engine():
    return new_engine(map_name="standard", seats=SEATS, public_briefing="Italy is Austria's vassal.")


# --- creation ---------------------------------------------------------------

def test_a_seat_must_control_a_power_of_the_map():
    with pytest.raises(UnknownSeat):
        new_engine(map_name="standard", seats=[{"seat": "X", "power": "ATLANTIS"}])


def test_an_invalid_ambition_is_refused_at_creation():
    with pytest.raises(InvalidCondition):
        new_engine(map_name="standard", seats=[{"seat": "X", "power": "ITALY",
                                                         "ambition": {"kind": "k", "text": "t", "full": {"type": "nope"}}}])


def test_powers_without_a_seat_stay_on_the_board_and_hold(engine):
    result = engine.adjudicate()
    assert "FRANCE" not in result.orders           # outputs speak in seats only
    assert engine.view("MILAN").board["FRANCE"].units == ["F BRE", "A MAR", "A PAR"]


# --- view ---------------------------------------------------------------------

def test_view_of_a_seat(engine):
    v = engine.view("MILAN")
    assert (v.seat, v.phase, v.me.power) == ("MILAN", "S1901M", "ITALY")
    assert sorted(v.me.units) == ["A ROM", "A VEN", "F NAP"]
    assert sorted(v.me.home_centres) == ["NAP", "ROM", "VEN"]
    assert v.me.briefing == "You are sworn to Austria."
    assert v.public_briefing == "Italy is Austria's vassal."
    assert v.me.orders_submitted is False


def test_board_facts_carry_when_and_how_they_were_learned(engine):
    fact = engine.view("MILAN").board["AUSTRIA"]
    assert (fact.observed_at, fact.source, fact.reliability) == ("S1901M", "direct", "certain")


def test_unknown_seat(engine):
    with pytest.raises(UnknownSeat):
        engine.view("PARIS")


# --- orders -------------------------------------------------------------------

def test_legal_orders_and_check(engine):
    assert "A ROM - APU" in engine.legal_orders("MILAN")["ROM"]
    check = engine.check("MILAN", ["A ROM - TUN"])
    assert check.verdicts[0].code == "NO_CONVOY_PATH"


def test_submit_is_all_or_nothing(engine):
    engine.submit("MILAN", ["A ROM - APU"])
    with pytest.raises(SubmitRefused) as refused:
        engine.submit("MILAN", ["A VEN - TYR", "A ROM - TUN"])
    assert not refused.value.check.valid
    assert engine.submitted("MILAN") == ["A ROM - APU"]          # the earlier set is untouched


def test_submit_stores_the_normalised_set_and_replaces_the_previous_one(engine):
    engine.submit("MILAN", ["a rom-apu"])
    engine.submit("MILAN", ["A ROM - TUS", "F NAP - ION"])
    assert sorted(engine.submitted("MILAN")) == ["A ROM - TUS", "F NAP - ION"]
    assert engine.view("MILAN").me.orders_submitted is True


# --- adjudication ---------------------------------------------------------------

def test_adjudication_marks_seats_that_submitted_nothing(engine):
    engine.submit("MILAN", ["A VEN - TRI"])
    result = engine.adjudicate()
    assert result.phase == "S1901M"
    assert result.orders["MILAN"].defaulted is False
    assert result.orders["VIENNA"].defaulted is True
    assert engine.view("MILAN").phase == "F1901M"
    assert engine.submitted("MILAN") == []                    # a new phase starts with no orders


def test_acts_speak_in_seats(engine):
    engine.submit("MILAN", ["A VEN - TRI"])
    engine.adjudicate()
    acts = engine.acts()
    assert [(a.type, a.by, a.against, a.province) for a in acts] == [("attacked_unit", "MILAN", "VIENNA", "TRI")]


def test_no_moves_no_acts(engine):
    engine.adjudicate()
    assert engine.acts() == []


def test_winters_are_recorded_and_ambitions_graded(engine):
    engine.submit("MILAN", ["F NAP - ION"])
    engine.adjudicate()                                        # S1901M
    engine.submit("MILAN", ["F ION - TUN"])
    engine.adjudicate()                                        # F1901M -> winter 1901
    status = engine.ambition("MILAN")
    assert status.kind == "Liberty"
    assert status.grades == {1901: "full"}                     # ROM NAP VEN TUN, 4 >= Austria's 3
    assert engine.ambition("VIENNA") is None


def test_same_orders_give_the_same_game():
    def play():
        e = new_engine(map_name="standard", seats=SEATS)
        e.submit("MILAN", ["A VEN - TRI", "A ROM - VEN"])
        e.submit("VIENNA", ["A VIE - TRI", "F TRI - ADR"])
        return e.adjudicate(), e.acts()
    assert play() == play()


# --- snapshots and forks -----------------------------------------------------------

def test_fork_restarts_from_the_start_of_a_past_phase(engine):
    engine.submit("MILAN", ["A VEN - TRI"])
    engine.adjudicate()
    engine.submit("MILAN", ["A VEN - TRI"])
    engine.adjudicate()
    fork = engine.fork("F1901M")
    assert fork.view("MILAN").phase == "F1901M"
    assert [a.phase for a in fork.acts()] == ["S1901M"]        # acts after the fork point are gone
    assert fork.view("MILAN").public_briefing == engine.view("MILAN").public_briefing


def test_fork_of_a_phase_not_played(engine):
    with pytest.raises(KeyError):
        engine.fork("S1905M")


def test_whole_engine_survives_serialisation(engine):
    import json
    engine.submit("MILAN", ["A VEN - TRI"])
    engine.adjudicate()
    copy = engine_from_dict(json.loads(json.dumps(engine.to_dict())))
    assert copy.view("MILAN") == engine.view("MILAN")
    assert copy.acts() == engine.acts()


def test_status(engine):
    s = engine.status()
    assert s.phase == "S1901M"
    assert [(x.seat, x.power, x.eliminated, x.has_orders) for x in s.seats] == [("MILAN", "ITALY", False, True), ("VIENNA", "AUSTRIA", False, True)]
    assert sorted(s.centres["AUSTRIA"]) == ["BUD", "TRI", "VIE"]


def test_in_a_retreat_phase_only_dislodged_seats_have_orders():
    e = new_engine(map_name="standard", seats=SEATS)
    e.adjudicator.place_units({"ITALY": ["A TYR", "A VEN"], "AUSTRIA": ["A TRI"]})
    e.submit("MILAN", ["A VEN - TRI", "A TYR S A VEN - TRI"])
    e.adjudicate()
    assert {x.seat: x.has_orders for x in e.status().seats} == {"MILAN": False, "VIENNA": True}


def test_phases_played(engine):
    engine.adjudicate()
    assert engine.phases() == ["S1901M", "F1901M"]


# --- commitments and what-if (ADR-002) ----------------------------------------------

def test_commitments_are_judged_against_the_phase_as_played(engine):
    engine.submit("MILAN", ["A VEN - TYR", "A ROM - APU"])
    engine.adjudicate()
    verdicts = engine.judge("S1901M", [
        {"id": "a", "term": {"by": "MILAN", "type": "keep_out", "provinces": ["TRI", "TYR"]}, "toward": "VIENNA"},
        {"id": "b", "term": {"by": "MILAN", "type": "hold", "unit": "NAP"}, "toward": "VIENNA"},        # no order: held
        {"id": "c", "term": {"by": "VIENNA", "type": "non_aggression", "toward": "MILAN"}, "toward": "MILAN"},
        {"id": "d", "term": {"by": "MILAN", "type": "alliance", "toward": "VIENNA"}, "toward": "VIENNA"}])
    assert verdicts == [{"id": "a", "verdict": "broken"}, {"id": "b", "verdict": "kept"},
                        {"id": "c", "verdict": "kept"}, {"id": "d", "verdict": "uncheckable"}]


def test_judging_a_phase_not_resolved_is_refused(engine):
    with pytest.raises(KeyError):
        engine.judge("S1901M", [])


def test_the_record_of_played_phases_survives_persistence(engine):
    import json
    engine.submit("MILAN", ["A VEN - TYR"])
    engine.adjudicate()
    copy = engine_from_dict(json.loads(json.dumps(engine.to_dict())))
    term = {"id": "a", "term": {"by": "MILAN", "type": "move", "unit": "VEN", "target": "TYR"}, "toward": "VIENNA"}
    assert copy.judge("S1901M", [term]) == [{"id": "a", "verdict": "kept"}]


def test_simulate_shows_an_outcome_and_changes_nothing(engine):
    engine.submit("VIENNA", ["A VIE - TYR"])                  # stored, private: the simulation must not see it
    result = engine.simulate({"MILAN": ["A VEN - TYR"]})
    assert result.phase == "S1901M"
    milan = {o.order: o.outcome for o in result.orders["MILAN"].orders}
    assert milan["A VEN - TYR"] == "succeeded"                # Vienna's real order is ignored: others hold
    assert engine.view("MILAN").phase == "S1901M" and engine.submitted("VIENNA") == ["A VIE - TYR"]
    assert engine.phases() == ["S1901M"] and engine.acts() == []


def test_simulate_with_both_sides_bounces(engine):
    result = engine.simulate({"MILAN": ["A VEN - TYR"], "VIENNA": ["A VIE - TYR"]})
    assert {o.order: o.outcome for o in result.orders["MILAN"].orders}["A VEN - TYR"] == "bounced"


def test_simulate_refuses_invalid_orders_seat_by_seat(engine):
    from engine.rules_engine import SimulationRefused
    with pytest.raises(SimulationRefused) as refused:
        engine.simulate({"MILAN": ["A VEN - TYR"], "VIENNA": ["A VIE - ROM"]})
    assert set(refused.value.checks) == {"VIENNA"} and refused.value.checks["VIENNA"].valid is False
