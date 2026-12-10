"""Choosing orders: greedy, characterful, and bound by the court's own word."""
import json

import pytest

from court.domain.ledger import Ledger
from court.domain.personality import Personality
from court.domain.strategy import Obligations, Situation, choose_orders, obligations_from
from court.tests.conftest import FIX

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]


@pytest.fixture(scope="module")
def opening():
    return json.loads((FIX / "view_ITALY_S1901M.json").read_text())["board"]


def situation(geo, board, legal, me="ITALY", builds=0, phase="S1901M"):
    return Situation(me=me, phase=phase, board=board, legal=legal, builds_allowed=builds,
                     power_of={p: p for p in POWERS}, geo=geo)


def orders(sit, personality=Personality(), ledger=None, obligations=Obligations()):
    return choose_orders(sit, personality, ledger or Ledger(me=sit.me, half_life=4.0), obligations)


def dests(chosen):
    return {o.split(" - ")[1][:3] for o in chosen if " - " in o}


def test_one_legal_order_per_unit_and_no_two_units_into_one_place(geo, opening, legal_s1901):
    for me in POWERS:
        chosen = orders(situation(geo, opening, legal_s1901[me], me))
        assert len(chosen) == len(legal_s1901[me]) and all(o in sum(legal_s1901[me].values(), []) for o in chosen)
        moves = [o.split(" - ")[1][:3] for o in chosen if " - " in o]
        assert len(moves) == len(set(moves))


def test_an_ambition_draws_the_armies(geo, opening, legal_s1901):
    tunis = orders(situation(geo, opening, legal_s1901["ITALY"]), Personality(targets={"TUN": 3.0}))
    assert geo.distance(next(o for o in tunis if o.startswith("F NAP")).replace("F NAP - ", "F "), "TUN") == 1


def test_an_aggressive_italy_goes_for_trieste_unless_austria_is_an_ally(geo, opening, legal_s1901):
    hawk = Personality(aggression=1.0, targets={"TRI": 2.0})
    assert "A VEN - TRI" in orders(situation(geo, opening, legal_s1901["ITALY"]), hawk)
    friends = Ledger(me="ITALY", half_life=4.0, start={"AUSTRIA": 0.6})
    assert "TRI" not in dests(orders(situation(geo, opening, legal_s1901["ITALY"]), hawk, friends))


def test_a_promise_forbids_and_a_man_of_his_word_obeys(geo, opening, legal_s1901):
    hawk, promise = Personality(aggression=1.0, word=1.0, targets={"TRI": 2.0}), Obligations(forbidden={"TRI", "TYR"})
    assert not dests(orders(situation(geo, opening, legal_s1901["ITALY"]), hawk, obligations=promise)) & {"TRI", "TYR"}


def test_a_liar_breaks_a_promise_when_the_prize_is_big_enough(geo, opening, legal_s1901):
    liar = Personality(aggression=1.0, word=0.0, targets={"TRI": 3.0})
    assert "A VEN - TRI" in orders(situation(geo, opening, legal_s1901["ITALY"]), liar, obligations=Obligations(forbidden={"TRI"}))


def test_promised_orders_are_given(geo, opening, legal_s1901):
    promise = Obligations(required={"VEN": "A VEN H", "ROM": "A ROM S A VEN"})
    chosen = orders(situation(geo, opening, legal_s1901["ITALY"]), Personality(word=1.0), obligations=promise)
    assert {"A VEN H", "A ROM S A VEN"} <= set(chosen)


def test_obligations_from_commitments(geo, opening):
    sit = situation(geo, opening, {})
    terms = [{"by": "ITALY", "type": "keep_out", "provinces": ["TYR"]},
             {"by": "ITALY", "type": "non_aggression", "toward": "AUSTRIA"},
             {"by": "ITALY", "type": "hold", "unit": "VEN"},
             {"by": "ITALY", "type": "support_hold", "unit": "ROM", "target": "VEN"},
             {"by": "ITALY", "type": "move", "unit": "NAP", "target": "ION"},
             {"by": "AUSTRIA", "type": "keep_out", "provinces": ["VEN"]}]              # Austria's word, not mine
    ob = obligations_from(terms, sit)
    assert ob.forbidden == {"TYR", "TRI", "VIE", "BUD"}
    assert ob.required == {"VEN": "A VEN H", "ROM": "A ROM S A VEN", "NAP": "F NAP - ION"}


def test_builds_go_home_and_disbands_shed_the_farthest(geo, opening):
    sit = situation(geo, {**opening, "ITALY": {"units": ["A TUN"], "centres": ["NAP", "ROM", "VEN", "TUN"]}},
                    {"NAP": ["A NAP B", "F NAP B", "WAIVE"], "ROM": ["A ROM B", "F ROM B", "WAIVE"], "VEN": ["A VEN B", "F VEN B", "WAIVE"]},
                    builds=2, phase="W1901A")
    built = orders(sit)
    assert len(built) == 2 and len({o[2:5] for o in built}) == 2 and any(o.startswith("F") for o in built)
    far = situation(geo, {**opening, "ITALY": {"units": ["A VEN", "A MOS"], "centres": ["VEN"]}},
                    {"VEN": ["A VEN D"], "MOS": ["A MOS D"]}, builds=-1, phase="W1901A")
    assert orders(far) == ["A MOS D"]


def test_a_dislodged_unit_retreats_home_rather_than_away(geo, opening):
    sit = situation(geo, opening, {"TRI": ["A TRI R VEN", "A TRI R ALB", "A TRI D"]}, phase="S1901R")
    assert orders(sit) == ["A TRI R VEN"]


def test_an_idle_unit_backs_a_move_of_its_own_side(geo, opening):
    board = {**opening, "ITALY": {"units": ["A VEN", "A TYR"], "centres": ["NAP", "ROM", "VEN"]}}
    legal = {"VEN": ["A VEN H", "A VEN - TRI", "A VEN S A TYR - TRI"], "TYR": ["A TYR H", "A TYR - TRI", "A TYR S A VEN - TRI"]}
    chosen = orders(situation(geo, board, legal), Personality(aggression=1.0, targets={"TRI": 2.0}))
    assert sorted(chosen) in (["A TYR - TRI", "A VEN S A TYR - TRI"], ["A TYR S A VEN - TRI", "A VEN - TRI"])


def test_non_aggression_covers_the_partners_units_away_from_home(geo, opening):
    board = {**opening, "AUSTRIA": {"units": ["A TYR"], "centres": ["VIE"]}}
    assert obligations_from([{"by": "ITALY", "type": "non_aggression", "toward": "AUSTRIA"}], situation(geo, board, {})).forbidden == {"TYR", "VIE"}


def test_a_peaceful_ruler_leaves_neutral_lands_alone_but_not_enemy_ones(geo, opening, legal_s1901):
    dove = Personality(aggression=0.0)
    assert not dests(orders(situation(geo, opening, legal_s1901["ITALY"]), dove)) & {"TRI", "VIE", "MAR"}
    wronged = Ledger(me="ITALY", half_life=4.0, start={"AUSTRIA": -0.6})
    assert "TRI" in dests(orders(situation(geo, opening, legal_s1901["ITALY"]), dove, wronged))


@pytest.mark.parametrize("me", POWERS)
def test_the_choice_does_not_depend_on_the_order_orders_are_listed_in(geo, opening, legal_s1901, me):
    """The engine lists legal orders in no promised order (it varies between processes); the court must not care."""
    import random
    base = orders(situation(geo, opening, legal_s1901[me], me))
    for seed in range(5):
        rng = random.Random(seed)
        shuffled = {loc: rng.sample(opts, len(opts)) for loc, opts in rng.sample(list(legal_s1901[me].items()), len(legal_s1901[me]))}
        assert sorted(orders(situation(geo, opening, shuffled, me))) == sorted(base)
