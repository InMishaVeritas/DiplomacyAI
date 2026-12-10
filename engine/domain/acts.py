"""Registry of acts: what each power observably did to the others in one resolved phase.

Facts only. A promise is never an act; whether an act breaks a promise is for the seats to judge.
"""
from engine.domain.model import Act, Board, Resolution
from engine.domain.orders import OrderSyntaxError, parse_order


def derive_acts(before: Board, resolution: Resolution) -> list[Act]:
    raw: list[dict] = []
    unit_owner = {u[2:5]: p for p, units in before.units.items() for u in units}
    centre_owner = {c: p for p, centres in before.centres.items() for c in centres}

    for power, outcomes in resolution.orders.items():
        for oc in outcomes:
            if oc.implicit:
                continue
            try:
                order = parse_order(oc.order)
            except OrderSyntaxError:
                continue
            act = _act_of_order(power, order, unit_owner, centre_owner)
            if act:
                raw.append(act | {"order": oc.order, "outcome": oc.outcome})

    for d in resolution.dislodged:
        raw.append({"type": "dislodged_unit", "by": d.attacker_power, "against": d.power, "province": d.unit[2:5]})

    after = resolution.board_after
    for power, centres in after.centres.items():
        for c in centres:
            if c not in before.centres.get(power, []):
                raw.append({"type": "captured_centre", "by": power, "against": centre_owner.get(c), "province": c})
    for power in before.units:
        had_something = before.units.get(power) or before.centres.get(power)
        if had_something and not after.units.get(power) and not after.centres.get(power):
            raw.append({"type": "eliminated", "by": power})

    return [Act(id=f"{resolution.phase}-{i}", phase=resolution.phase, **a) for i, a in enumerate(raw, start=1)]


def _act_of_order(power, order, unit_owner, centre_owner) -> dict | None:
    if order.verb == "-":
        dest = order.dest[:3]
        if unit_owner.get(dest) not in (None, power):
            return {"type": "attacked_unit", "by": power, "against": unit_owner[dest], "province": dest}
        if centre_owner.get(dest) not in (None, power):
            return {"type": "moved_into_territory", "by": power, "against": centre_owner[dest], "province": dest}
        return None
    if order.verb == "S":
        beneficiary = unit_owner.get(order.target_unit[2:5])
        if beneficiary in (None, power):
            return None
        dest = order.dest[:3] if order.dest else None
        victim = (unit_owner.get(dest) or centre_owner.get(dest)) if dest else None
        return {"type": "supported_foreign_unit", "by": power, "beneficiary": beneficiary,
                "against": victim if victim not in (beneficiary, None) else None,
                "province": dest or order.target_unit[2:5]}
    return None
