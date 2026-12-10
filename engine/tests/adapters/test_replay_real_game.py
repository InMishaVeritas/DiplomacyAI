"""End-to-end contract: replay a real 1901-1906 game, phase by phase, through domain + adapter."""
import json
from pathlib import Path

import pytest

from engine.adapters.paquette import PaquetteAdjudicator
from engine.domain.acts import derive_acts
from engine.domain.checking import check_orders

GAME = json.loads((Path(__file__).parent.parent / "fixtures" / "game_deepseek_g3.json").read_text())["phases"]


@pytest.fixture(scope="module")
def replay():
    """Yields (recorded phase, board before, adjudicator state before resolving) for every phase."""
    adj = PaquetteAdjudicator.new_game("standard")
    steps = []
    for recorded in GAME:
        board = adj.board()
        legal = {p: adj.legal_orders(p) for p in board.units}
        checks = {p: check_orders(p, orders, adj) for p, orders in recorded["orders"].items()}
        legal_rejected = [(p, o) for p, by_loc in legal.items() for os in by_loc.values() for o in os
                          if not check_orders(p, [o], adj).valid]
        for p, orders in recorded["orders"].items():
            adj.set_orders(p, orders)
        if recorded is GAME[-1]:
            steps.append((recorded, board, checks, legal_rejected, None, None))
            break
        resolution = adj.resolve()
        steps.append((recorded, board, checks, legal_rejected, resolution, derive_acts(board, resolution)))
    return steps


def test_phases_follow_the_recorded_game(replay):
    assert [board.phase for _, board, *_ in replay] == [r["phase"] for r in GAME]


def test_recorded_positions_match_at_every_phase(replay):
    for recorded, board, *_ in replay:
        assert {p: sorted(c) for p, c in board.centres.items()} == {p: sorted(c) for p, c in recorded["centres"].items()}, recorded["phase"]
        # the harness lists dislodged units among the units with a '*' prefix; the board keeps them apart
        standing = {p: sorted(u for u in us if not u.startswith("*")) for p, us in recorded["units"].items()}
        dislodged = {p: sorted(u[1:] for u in us if u.startswith("*")) for p, us in recorded["units"].items()}
        assert {p: sorted(u) for p, u in board.units.items()} == standing, recorded["phase"]
        assert board.dislodged == {p: d for p, d in dislodged.items() if d}, recorded["phase"]


def test_orders_played_in_the_real_game_are_accepted(replay):
    for recorded, _, checks, *_ in replay:
        for power, check in checks.items():
            assert check.valid, (recorded["phase"], power, [v for v in check.verdicts if not v.ok])


def test_domain_never_refuses_a_legal_order_in_any_phase(replay):
    for recorded, _, _, legal_rejected, *_ in replay:
        assert legal_rejected == [], recorded["phase"]


def test_acts_are_derived_for_every_resolved_phase(replay):
    acts = [a for *_, resolution, phase_acts in replay if resolution for a in phase_acts]
    assert {a.type for a in acts} >= {"attacked_unit", "supported_foreign_unit", "captured_centre"}
