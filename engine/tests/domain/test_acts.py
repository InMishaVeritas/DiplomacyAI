"""Registry of acts: observable facts derived from one resolved phase. Pure."""
from engine.domain.acts import derive_acts
from engine.domain.model import Board, Dislodgement, OrderOutcome, Resolution

BEFORE = Board(phase="S1902M",
               units={"ITALY": ["A VEN", "A TYR", "F ION"], "AUSTRIA": ["A TRI", "A VIE"], "TURKEY": ["A BUL"]},
               centres={"ITALY": ["ROM", "NAP", "VEN", "TUN"], "AUSTRIA": ["TRI", "VIE", "BUD", "SER"], "TURKEY": ["BUL"]})


def resolution(orders, dislodged=(), after=None):
    return Resolution(phase=BEFORE.phase, orders=orders, dislodged=list(dislodged), board_after=after or BEFORE)


def kinds(acts):
    return [(a.type, a.by, a.against, a.province) for a in acts]


def test_attacking_a_foreign_unit_is_recorded_even_when_it_fails():
    acts = derive_acts(BEFORE, resolution({"ITALY": [OrderOutcome("A VEN - TRI", "bounced")]}))
    assert kinds(acts) == [("attacked_unit", "ITALY", "AUSTRIA", "TRI")]
    assert acts[0].outcome == "bounced"


def test_moving_into_an_empty_foreign_centre():
    acts = derive_acts(BEFORE, resolution({"ITALY": [OrderOutcome("A TYR - BUD", "succeeded")]}))
    assert kinds(acts) == [("moved_into_territory", "ITALY", "AUSTRIA", "BUD")]


def test_moving_into_neutral_or_own_ground_is_not_an_act():
    acts = derive_acts(BEFORE, resolution({"ITALY": [OrderOutcome("A TYR - BOH", "succeeded"), OrderOutcome("F ION - TUN", "succeeded")]}))
    assert acts == []


def test_supporting_a_foreign_unit_names_the_beneficiary_and_the_victim():
    acts = derive_acts(BEFORE, resolution({"TURKEY": [OrderOutcome("A BUL S A VEN - TRI", "succeeded")]}))
    assert [(a.type, a.by, a.beneficiary, a.against, a.province) for a in acts] == [
        ("supported_foreign_unit", "TURKEY", "ITALY", "AUSTRIA", "TRI")]


def test_supporting_a_foreign_hold_has_no_victim():
    acts = derive_acts(BEFORE, resolution({"TURKEY": [OrderOutcome("A BUL S A TRI", "succeeded")]}))
    assert [(a.type, a.beneficiary, a.against) for a in acts] == [("supported_foreign_unit", "AUSTRIA", None)]


def test_supporting_your_own_unit_is_not_an_act():
    acts = derive_acts(BEFORE, resolution({"ITALY": [OrderOutcome("A TYR S A VEN", "succeeded")]}))
    assert acts == []


def test_dislodgement():
    d = Dislodgement(unit="A TRI", power="AUSTRIA", attacker_from="VEN", attacker_power="ITALY")
    acts = derive_acts(BEFORE, resolution({}, dislodged=[d]))
    assert kinds(acts) == [("dislodged_unit", "ITALY", "AUSTRIA", "TRI")]


def test_centres_changing_hands_and_elimination():
    after = Board(phase="W1902A", units={"ITALY": ["A VEN", "A TRI"], "AUSTRIA": [], "TURKEY": ["A BUL"]},
                  centres={"ITALY": ["ROM", "NAP", "VEN", "TUN", "TRI", "GRE"], "AUSTRIA": [], "TURKEY": ["BUL"]})
    before = Board(phase="F1902M", units=BEFORE.units, centres={**BEFORE.centres, "AUSTRIA": ["TRI"]})
    acts = derive_acts(before, Resolution(phase="F1902M", orders={}, dislodged=[], board_after=after))
    assert ("captured_centre", "ITALY", "AUSTRIA", "TRI") in kinds(acts)
    assert ("captured_centre", "ITALY", None, "GRE") in kinds(acts)          # neutral centre: nobody loses it
    assert ("eliminated", "AUSTRIA", None, None) in kinds(acts)


def test_ids_are_stable_and_unique():
    acts = derive_acts(BEFORE, resolution({"ITALY": [OrderOutcome("A VEN - TRI", "bounced"), OrderOutcome("A TYR - BUD", "succeeded")]}))
    assert [a.id for a in acts] == ["S1902M-1", "S1902M-2"]
