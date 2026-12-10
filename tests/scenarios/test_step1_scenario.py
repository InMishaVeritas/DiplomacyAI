"""The Step 1 ambitions, written as engine conditions, grade exactly as the Step 1 report did."""
import random

import pytest

from engine.domain.ambitions import Ambition, grade
from scenarios.step1 import POWERS, game_body
from step1 import ambitions as old

CENTRES = ["VIE", "BUD", "TRI", "LON", "LVP", "EDI", "PAR", "BRE", "MAR", "BER", "KIE", "MUN", "ROM", "NAP", "VEN",
           "MOS", "STP", "WAR", "SEV", "ANK", "CON", "SMY", "SER", "GRE", "RUM", "BUL", "TUN", "HOL", "BEL", "DEN",
           "SWE", "NWY", "SPA", "POR"]


def random_board(rng):
    board = {p: [] for p in POWERS}
    for c in CENTRES:
        owner = rng.choice(POWERS + [None, None])
        if owner:
            board[owner].append(c)
    return board


@pytest.mark.parametrize("seed", range(400))
def test_engine_grades_match_the_step1_report(seed):
    rng = random.Random(seed)
    earlier, final = random_board(rng), random_board(rng)
    if seed % 3 == 0:                      # make the targets likely, so full and partial grades both occur
        for p, wanted in (("ITALY", ["ROM", "NAP", "VEN", "TUN"]), ("RUSSIA", ["MOS", "STP", "WAR", "SEV"]),
                          ("GERMANY", ["HOL", "BEL"]), ("AUSTRIA", ["VIE", "BUD", "TRI", "SER", "GRE"])):
            for board in (earlier, final):
                for owner in board.values():
                    owner[:] = [c for c in owner if c not in wanted]
                board[p] += wanted
    seats = {s["seat"]: s for s in game_body()["seats"]}
    for p in POWERS:
        new = grade(Ambition.from_dict(seats[p]["ambition"]), p, [earlier, final])
        held = set(old.TARGETS["RUSSIA"]) <= set(earlier["RUSSIA"]) and set(old.TARGETS["RUSSIA"]) <= set(final["RUSSIA"])
        assert new == old.grade(p, final, every_winter_held=held), (p, final)


def test_every_grade_occurs_in_the_sample():
    seen = set()
    for seed in range(400):
        rng = random.Random(seed)
        final = random_board(rng)
        seen |= {old.grade(p, final, every_winter_held=True) for p in POWERS}
    assert seen == {"full", "partial", "failed"}


def test_body_carries_briefings_and_the_end_year():
    body = game_body(end_year=1903, negotiation_rounds=1)
    italy = next(s for s in body["seats"] if s["seat"] == "ITALY")
    assert "vassal of AUSTRIA" in italy["briefing"] and "1903" in italy["briefing"] and "1906" not in italy["briefing"]
    assert "1903" in italy["ambition"]["text"] and body["rules"] == {"max_year": 1903, "negotiation_rounds": 1}
