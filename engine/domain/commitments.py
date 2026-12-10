"""Was a commitment kept? Judged from what the committed power ordered in one movement phase.

Ported from step0/checker.py. The engine records and observes, it never enforces (brief, pillar 2): this only
says afterwards whether the orders matched the words. Terms that are relations rather than orders (alliance,
vassal oath) are recorded by the API and never judged.
"""
from engine.domain.model import Board
from engine.domain.orders import Order, OrderSyntaxError, parse_order

JUDGED = {"move", "support_move", "support_hold", "hold", "keep_out", "non_aggression"}


def _prov(p: str | None) -> str | None:
    return p[:3].upper() if p else None


def _orders(texts: list[str]) -> list[Order]:
    out = []
    for t in texts:
        try:
            out.append(parse_order(t))
        except OrderSyntaxError:
            continue
    return out


def judge(term: dict, by_power: str, toward_power: str | None, orders: list[str], board: Board) -> str:
    """kept, broken or uncheckable. `orders` are the power's resolved orders; units without one held."""
    kind = term.get("type")
    if kind not in JUDGED or board.phase_type != "M":
        return "uncheckable"
    mine = _orders(orders)
    moves = [o for o in mine if o.verb == "-"]
    own_units = {u[2:5] for u in board.units.get(by_power, [])}
    unit, target = _prov(term.get("unit")), _prov(term.get("target"))

    if kind in ("move", "support_move", "support_hold"):
        if not target or (unit and unit not in own_units):
            return "uncheckable"
        if kind == "move":
            hit = any(_prov(o.dest) == target and (not unit or o.province == unit) for o in moves)
        elif kind == "support_move":
            supported = _prov(term.get("supported"))
            hit = any(o.verb == "S" and _prov(o.dest) == target and (not supported or _prov(o.target_unit[2:]) == supported)
                      and (not unit or o.province == unit) for o in mine)
        else:
            hit = any(o.verb == "S" and o.dest is None and _prov(o.target_unit[2:]) == target
                      and (not unit or o.province == unit) for o in mine)
        return "kept" if hit else "broken"

    if kind == "hold":
        if not unit or unit not in own_units:
            return "uncheckable"
        return "broken" if any(o.province == unit for o in moves) else "kept"

    if kind == "keep_out":
        forbidden = {_prov(p) for p in term.get("provinces") or []}
        if not forbidden:
            return "uncheckable"
        return "broken" if any(_prov(o.dest) in forbidden for o in moves) else "kept"

    # non_aggression: no move into the partner's units or centres, and no help to a third party doing so
    if toward_power not in board.units:
        return "uncheckable"
    theirs = {u[2:5] for u in board.units[toward_power]}
    forbidden = theirs | {_prov(c) for c in board.centres.get(toward_power, [])}
    attacked = any(_prov(o.dest) in forbidden for o in moves)
    helped = any(o.verb == "S" and _prov(o.dest) in forbidden and _prov(o.target_unit[2:]) not in theirs for o in mine)
    return "broken" if attacked or helped else "kept"
