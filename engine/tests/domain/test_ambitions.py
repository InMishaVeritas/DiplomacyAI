"""Ambitions: typed board conditions, graded by the engine at the end of each winter. Pure."""
import pytest

from engine.domain.ambitions import Ambition, InvalidCondition, grade, grades_by_year

START = {"AUSTRIA": ["VIE", "BUD", "TRI"], "ITALY": ["ROM", "NAP", "VEN"], "RUSSIA": ["MOS", "STP", "WAR", "SEV"],
         "TURKEY": ["ANK", "CON", "SMY"], "ENGLAND": ["LON", "LVP", "EDI"], "FRANCE": ["PAR", "BRE", "MAR"]}

LIBERTY = Ambition.from_dict({
    "kind": "Liberty", "text": "...",
    "full": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]},
                                              {"type": "centres_vs", "other": "AUSTRIA", "op": ">="}]},
    "partial": {"type": "hold_all", "provinces": ["ROM", "NAP", "VEN", "TUN"]}})

CROWN = Ambition.from_dict({
    "kind": "Crown", "text": "...",
    "full": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["VIE", "BUD", "TRI"]},
                                              {"type": "hold_at_least", "provinces": ["SER", "GRE", "RUM", "BUL"], "n": 3}]},
    "partial": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["VIE", "BUD", "TRI"]},
                                                 {"type": "hold_at_least", "provinces": ["SER", "GRE", "RUM", "BUL"], "n": 2}]}})

BALANCE = Ambition.from_dict({
    "kind": "Balance", "text": "...",
    "full": {"type": "all_of", "conditions": [{"type": "max_centres_any", "n": 7}, {"type": "centres_at_least", "n": 5}]},
    "partial": {"type": "max_centres_any", "n": 8}})

DYNASTY = Ambition.from_dict({
    "kind": "Dynasty", "text": "...",
    "full": {"type": "held_every_winter", "provinces": ["MOS", "STP", "WAR", "SEV"]},
    "partial": {"type": "hold_all", "provinces": ["MOS", "STP", "WAR", "SEV"]}})

VENGEANCE = Ambition.from_dict({
    "kind": "Vengeance", "text": "...",
    "full": {"type": "all_of", "conditions": [{"type": "hold_all", "provinces": ["SEV"]}, {"type": "centres_vs", "other": "RUSSIA", "op": ">"}]},
    "partial": {"type": "any_of", "conditions": [{"type": "hold_all", "provinces": ["SEV"]}, {"type": "centres_vs", "other": "RUSSIA", "op": ">"}]}})


def with_(**changes):
    return {**START, **changes}


def test_liberty_full_partial_failed():
    assert grade(LIBERTY, "ITALY", [with_(ITALY=["ROM", "NAP", "VEN", "TUN"])]) == "full"            # 4 vs Austria's 3
    assert grade(LIBERTY, "ITALY", [with_(ITALY=["ROM", "NAP", "VEN", "TUN"], AUSTRIA=START["AUSTRIA"] + ["SER", "GRE"])]) == "partial"
    assert grade(LIBERTY, "ITALY", [START]) == "failed"


def test_crown_needs_the_home_centres_too():
    balkans = ["SER", "GRE", "RUM"]
    assert grade(CROWN, "AUSTRIA", [with_(AUSTRIA=START["AUSTRIA"] + balkans)]) == "full"
    assert grade(CROWN, "AUSTRIA", [with_(AUSTRIA=START["AUSTRIA"] + balkans[:2])]) == "partial"
    assert grade(CROWN, "AUSTRIA", [with_(AUSTRIA=["VIE", "BUD"] + balkans)]) == "failed"


def test_balance_looks_at_every_power():
    assert grade(BALANCE, "ENGLAND", [with_(ENGLAND=["LON", "LVP", "EDI", "NWY", "BEL"])]) == "full"
    france8 = ["PAR", "BRE", "MAR", "SPA", "POR", "BEL", "HOL", "MUN"]
    assert grade(BALANCE, "ENGLAND", [with_(FRANCE=france8, ENGLAND=["LON", "LVP", "EDI", "NWY", "DEN"])]) == "partial"
    assert grade(BALANCE, "ENGLAND", [with_(FRANCE=france8 + ["KIE"])]) == "failed"


def test_dynasty_uses_the_whole_history():
    lost_sev = with_(RUSSIA=["MOS", "STP", "WAR"], TURKEY=START["TURKEY"] + ["SEV"])
    assert grade(DYNASTY, "RUSSIA", [START, START, START]) == "full"
    assert grade(DYNASTY, "RUSSIA", [START, lost_sev, START]) == "partial"   # took it back
    assert grade(DYNASTY, "RUSSIA", [START, START, lost_sev]) == "failed"


def test_vengeance_any_of():
    assert grade(VENGEANCE, "TURKEY", [with_(TURKEY=START["TURKEY"] + ["SEV", "BUL"], RUSSIA=["MOS", "STP", "WAR"])]) == "full"
    assert grade(VENGEANCE, "TURKEY", [with_(TURKEY=START["TURKEY"] + ["BUL", "GRE"])]) == "partial"   # 5 > 4, no SEV
    assert grade(VENGEANCE, "TURKEY", [START]) == "failed"


def test_a_power_missing_from_the_board_holds_nothing():
    assert grade(LIBERTY, "ITALY", [{"AUSTRIA": ["VIE"]}]) == "failed"


def test_grades_by_year_grades_each_prefix_of_the_history():
    lost_sev = with_(RUSSIA=["MOS", "STP", "WAR"], TURKEY=START["TURKEY"] + ["SEV"])
    winters = {1901: START, 1902: lost_sev, 1903: START}
    assert grades_by_year(DYNASTY, "RUSSIA", winters) == {1901: "full", 1902: "failed", 1903: "partial"}


@pytest.mark.parametrize("bad", [
    {"type": "conquer_the_world"},
    {"type": "hold_all"},                                  # provinces missing
    {"type": "centres_vs", "other": "AUSTRIA", "op": "=="},
    {"type": "all_of", "conditions": []},
])
def test_invalid_conditions_are_refused_when_the_game_is_created(bad):
    with pytest.raises(InvalidCondition):
        Ambition.from_dict({"kind": "x", "text": "x", "full": bad})
