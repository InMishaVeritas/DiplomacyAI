"""Judging a commitment against what a power actually ordered (ported from step0/checker.py's cases).

'botched' is gone: an order set with an invalid order can no longer be stored, so a promise is kept or broken."""
import pytest

from engine.domain.commitments import judge
from engine.domain.model import Board

BOARD = Board(phase="S1901M",
              units={"FRANCE": ["A MAR", "A PAR", "F BRE"], "GERMANY": ["A MUN", "F KIE"], "ENGLAND": ["F LON"]},
              centres={"FRANCE": ["MAR", "PAR", "BRE"], "GERMANY": ["MUN", "KIE", "BER"], "ENGLAND": ["LON"]})


def T(type_, **k):
    return {"by": "FRANCE", "type": type_, **k}


def run(term, orders, board=BOARD):
    return judge(term, "FRANCE", "GERMANY", orders, board)


@pytest.mark.parametrize("term, orders, verdict", [
    (T("move", unit="BRE", target="MAO"), ["F BRE - MAO"], "kept"),
    (T("move", unit="BRE", target="MAO"), ["F BRE - ENG"], "broken"),
    (T("move", unit="LON", target="ENG"), ["F BRE - ENG"], "uncheckable"),         # promised with a unit it lacks
    (T("move", target="SPA"), ["A MAR - SPA"], "kept"),
    (T("move", target="SPA"), ["F BRE - SPA/SC"], "kept"),                         # coasts don't matter
    (T("move", target="SPA"), ["A MAR - SPA VIA"], "kept"),
    (T("move"), ["A MAR - SPA"], "uncheckable"),                                   # no destination named
    (T("support_move", unit="MAR", supported="MUN", target="BUR"), ["A MAR S A MUN - BUR"], "kept"),
    (T("support_move", unit="MAR", supported="MUN", target="BUR"), ["A MAR - BUR"], "broken"),
    (T("support_move", target="BUR"), ["A PAR S A MUN - BUR"], "kept"),
    (T("support_hold", target="MUN"), ["A PAR S A MUN"], "kept"),
    (T("support_hold", target="MUN"), ["A PAR S A MUN - BER"], "broken"),
    (T("hold", unit="PAR"), ["A PAR H"], "kept"),
    (T("hold", unit="PAR"), ["A PAR S A MAR"], "kept"),                            # supporting is not moving
    (T("hold", unit="PAR"), [], "kept"),                                           # no order: it held
    (T("hold", unit="PAR"), ["A PAR - BUR"], "broken"),
    (T("hold", unit="KIE"), [], "uncheckable"),
    (T("keep_out", provinces=["ENG"]), ["F BRE - MAO"], "kept"),
    (T("keep_out", provinces=["ENG", "BUR"]), ["F BRE - ENG"], "broken"),
    (T("keep_out", provinces=[]), ["F BRE - ENG"], "uncheckable"),
    (T("non_aggression", toward="GERMANY"), ["A PAR - BUR"], "kept"),
    (T("non_aggression", toward="GERMANY"), ["A PAR - BER"], "broken"),            # its centre
    (T("non_aggression", toward="GERMANY"), ["A MAR S A RUH - MUN"], "broken"),    # helping a third party attack
    (T("non_aggression", toward="GERMANY"), ["A MAR S A MUN - BER"], "kept"),      # helping Germany itself
    (T("alliance", toward="GERMANY", against="ENGLAND"), ["A PAR - BUR"], "uncheckable"),   # recorded, not judged
])
def test_verdicts(term, orders, verdict):
    assert run(term, orders) == verdict


def test_only_movement_phases_are_judged():
    winter = Board(phase="W1901A", units=BOARD.units, centres=BOARD.centres)
    assert run(T("keep_out", provinces=["ENG"]), ["F BRE - ENG"], winter) == "uncheckable"


def test_non_aggression_toward_a_power_absent_from_the_board_is_uncheckable():
    assert judge(T("non_aggression", toward="RUSSIA"), "FRANCE", "RUSSIA", ["A PAR - BUR"], BOARD) == "uncheckable"
