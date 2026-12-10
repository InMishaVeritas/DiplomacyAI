"""Orders for one seat, chosen by numbers: what a place is worth to this ruler, who owns it, what was promised.

Greedy and simple on purpose (ADR-002, strategy v0): it must make a court that plays characterfully, not well.
It knows the map as data and the orders the API says are legal; it never adjudicates.
"""
from dataclasses import dataclass, field, replace

from court.domain.geography import Geography
from court.domain.ledger import Ledger
from court.domain.personality import Personality



@dataclass(frozen=True)
class Situation:
    me: str
    phase: str
    board: dict[str, dict]                 # seat -> {units, centres}
    legal: dict[str, list[str]]            # location -> legal orders
    builds_allowed: int
    power_of: dict[str, str]
    geo: Geography


@dataclass(frozen=True)
class Obligations:
    forbidden: set[str] = field(default_factory=set)        # provinces my word keeps me out of
    required: dict[str, str] = field(default_factory=dict)  # location -> the order I promised


def obligations_from(terms: list[dict], sit: Situation) -> Obligations:
    """What my own accepted terms ask of my orders this phase."""
    units = {u[2:5]: u for seat in sit.board.values() for u in seat.get("units", [])}
    mine = {u[2:5]: u for u in sit.board.get(sit.me, {}).get("units", [])}
    forbidden, required = set(), {}
    for t in terms:
        if t.get("by") != sit.me:
            continue
        kind, unit, target = t["type"], (t.get("unit") or "")[:3], (t.get("target") or "")[:3]
        if kind == "keep_out":
            forbidden |= {p[:3] for p in t.get("provinces") or []}
        elif kind == "non_aggression" and t.get("toward") in sit.board:
            other = sit.board[t["toward"]]
            forbidden |= {u[2:5] for u in other.get("units", [])} | {c[:3] for c in other.get("centres", [])}
        elif unit in mine:
            if kind == "hold":
                required[unit] = f"{mine[unit]} H"
            elif kind == "move" and target:
                required[unit] = f"{mine[unit]} - {t['target']}"
            elif kind == "support_hold" and target in units:
                required[unit] = f"{mine[unit]} S {units[target]}"
            elif kind == "support_move" and target and (t.get("supported") or "")[:3] in units:
                required[unit] = f"{mine[unit]} S {units[t['supported'][:3]]} - {target}"
    return Obligations(forbidden=forbidden, required=required)


class _Values:
    def __init__(self, sit: Situation, p: Personality, ledger: Ledger):
        self.sit, self.p, self.ledger = sit, p, ledger
        self.owner = {c[:3]: seat for seat, s in sit.board.items() for c in s.get("centres", [])}
        self.occupant = {u[2:5]: seat for seat, s in sit.board.items() for u in s.get("units", [])}

    def factor(self, seat: str | None) -> float:
        if seat is None:
            return 1.0
        a = self.p.aggression                    # a peaceful ruler takes only what is free or hostile; an ally is safe,
        return {"Ally": -0.5, "Friendly": a - 0.6, "Neutral": a,       # a friend only from the ambitious
                "Suspicious": 0.3 + 0.7 * a, "Enemy": 0.8 + 0.6 * a}[self.ledger.stance(seat)]

    def place(self, prov: str) -> float:
        """Worth of standing on a province now."""
        me = self.sit.me
        bonus = self.p.targets.get(prov, 0.0)
        if prov in self.sit.geo.centres and self.owner.get(prov) != me:
            return (1.0 + bonus) * self.factor(self.owner.get(prov))
        occupant = self.occupant.get(prov)
        if occupant and occupant != me and self.factor(occupant) < 0:
            return self.factor(occupant)
        return bonus * 0.5

    def approach(self, unit_type: str, prov: str) -> float:
        best = 0.0
        for c in self.sit.geo.centres | set(self.p.targets):
            if self.owner.get(c) == self.sit.me:
                continue
            d = self.sit.geo.distance(f"{unit_type} {prov}", c)
            if d:
                best = max(best, self.place(c) / (1 + d))
        return 0.5 * best

    def threatened(self, prov: str) -> bool:
        if self.owner.get(prov) != self.sit.me:
            return False
        for seat, s in self.sit.board.items():
            if seat != self.sit.me and self.ledger.stance(seat) not in ("Ally",):
                if any(prov in self.sit.geo.neighbours(u) for u in s.get("units", [])):
                    return True
        return False


def choose_orders(sit: Situation, p: Personality, ledger: Ledger, ob: Obligations = Obligations()) -> list[str]:
    """Ties are broken by the orders' text, never by the order the API listed them in."""
    sit = replace(sit, legal={loc: sorted(sit.legal[loc]) for loc in sorted(sit.legal)})
    if sit.phase.endswith("A"):
        return _adjust(sit)
    if sit.phase.endswith("R"):
        return _retreat(sit, _Values(sit, p, ledger))
    return _move(sit, p, _Values(sit, p, ledger), ob)


def _dest(order: str) -> str | None:
    return order.split(" - ")[1][:3] if " - " in order and " S " not in order else None


def _move(sit: Situation, p: Personality, v: _Values, ob: Obligations) -> list[str]:
    own = {u[2:5] for u in sit.board.get(sit.me, {}).get("units", [])}
    scored = []
    for loc, options in sit.legal.items():
        for o in options:
            dest = _dest(o)
            if dest:
                if dest in own:
                    continue
                s = v.place(dest) + v.approach(o[0], dest)
                if dest in ob.forbidden:
                    s -= 3.0 * p.word ** 2                  # the price of a broken word, to this ruler
            elif o.endswith(" H"):
                s = 0.4 + 0.4 * (1 - p.risk) if v.threatened(loc) else 0.05
            else:
                s = 0.0                                          # supports: second pass
            if ob.required.get(loc) == o:
                s += 0.5 + 3.0 * p.word
            scored.append((s, loc, o))
    chosen, claimed = {}, set()
    for s, loc, o in sorted(scored, key=lambda x: -x[0]):
        dest = _dest(o) or loc
        if loc in chosen or dest in claimed:
            continue
        chosen[loc], _ = o, claimed.add(dest)
    moves = {_dest(o): o.split(" - ")[0] for o in chosen.values() if _dest(o)}
    for loc, o in chosen.items():              # idle units back a move of mine (a supporter stays, so it still defends)
        if o.endswith(" H") and ob.required.get(loc) != o:
            backing = [x for x in sit.legal[loc] if " S " in x and _support_of(x) in {(u, d) for d, u in moves.items()}]
            if backing:
                chosen[loc] = backing[0]
    return [chosen[loc] for loc in sit.legal if loc in chosen]


def _support_of(order: str) -> tuple[str, str] | None:
    tail = order.split(" S ", 1)[1]
    return (tail.split(" - ")[0], tail.split(" - ")[1][:3]) if " - " in tail else None


def _retreat(sit: Situation, v: _Values) -> list[str]:
    out, taken = [], set()
    for loc, options in sit.legal.items():
        def score(o):
            if " R " not in o or o.split(" R ")[1][:3] in taken:
                return -1.0
            prov = o.split(" R ")[1][:3]
            return 2.0 if v.owner.get(prov) == sit.me else v.place(prov) + v.approach(o[0], prov)
        best = max(options, key=score)
        out.append(best)
        if " R " in best:
            taken.add(best.split(" R ")[1][:3])
    return out


def _adjust(sit: Situation) -> list[str]:
    units = sit.board.get(sit.me, {}).get("units", [])
    n = sit.builds_allowed
    if n > 0:
        armies, fleets, out = sum(u[0] == "A" for u in units), sum(u[0] == "F" for u in units), []
        for loc in sorted(sit.legal)[:n]:
            builds = [o for o in sit.legal[loc] if o.endswith(" B")]
            fleet = next((o for o in builds if o[0] == "F"), None)
            pick = fleet if fleet and fleets * 2 < armies + 1 else next((o for o in builds if o[0] == "A"), builds[0] if builds else None)
            if pick:
                out.append(pick)
                armies, fleets = armies + (pick[0] == "A"), fleets + (pick[0] == "F")
        return out
    if n < 0:
        centres = [c[:3] for c in sit.board.get(sit.me, {}).get("centres", [])]
        def far(loc):
            unit = sit.legal[loc][0][:-2]
            ds = [d for d in (sit.geo.distance(unit, c) for c in centres) if d is not None]
            return min(ds) if ds else 99
        return [next(o for o in sit.legal[loc] if o.endswith(" D")) for loc in sorted(sit.legal, key=far, reverse=True)[:-n]]
    return []
