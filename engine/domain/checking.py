"""Check a seat's whole order set: syntax, units, duplicates here; movement rules by the adjudicator."""
from engine.domain.model import IssueCode, OrderCheck, Rejected, Verdict
from engine.domain.orders import Order, OrderSyntaxError, parse_order
from engine.domain.ports import Adjudicator

MAX_SUGGESTIONS = 3
VERBS_BY_PHASE = {"M": ("movement", {"H", "-", "S", "C"}),
                  "R": ("retreat", {"R", "D"}),
                  "A": ("adjustment", {"B", "D", "WAIVE"})}


def check_orders(power: str, texts: list[str], adjudicator: Adjudicator) -> OrderCheck:
    board = adjudicator.board()
    ordered_provinces: set[str] = set()
    verdicts = [_check_one(power, text, adjudicator, ordered_provinces) for text in texts]
    without = [u for u in board.units.get(power, []) if u[2:5] not in ordered_provinces] if board.phase_type == "M" else []
    return OrderCheck(phase=board.phase, verdicts=verdicts, units_without_order=without)


def _check_one(power: str, text: str, adjudicator: Adjudicator, ordered_provinces: set[str]) -> Verdict:
    try:
        order = parse_order(text)
    except OrderSyntaxError as e:
        return Verdict(order=text, ok=False, code=IssueCode.BAD_SYNTAX, reason=str(e))

    phase_name, allowed = VERBS_BY_PHASE[adjudicator.board().phase_type]
    if order.verb not in allowed:
        return Verdict(order=text, ok=False, code=IssueCode.WRONG_PHASE_TYPE,
                       reason=f"{order.text} is not an order for a {phase_name} phase.")

    unknown = _unknown_locations(order, adjudicator.provinces())
    if unknown:
        return Verdict(order=text, ok=False, code=IssueCode.UNKNOWN_PROVINCE,
                       reason=f"Unknown province: {', '.join(unknown)}.")

    problem = _unit_problem(power, order, adjudicator)
    if problem:
        return Verdict(order=text, ok=False, code=problem[0], reason=problem[1])

    if order.verb != "WAIVE":
        if order.province in ordered_provinces:
            return Verdict(order=text, ok=False, code=IssueCode.DUPLICATE_UNIT,
                           reason=f"{order.unit} already has an order in this set.")
        ordered_provinces.add(order.province)

    answer = adjudicator.validate(power, order.text)
    if isinstance(answer, Rejected):
        return Verdict(order=text, ok=False, code=answer.code, reason=answer.reason,
                       suggestions=_suggestions(order, adjudicator.legal_orders(power)))
    return Verdict(order=text, ok=True, normalised=answer.normalised)


def _unknown_locations(order: Order, provinces: set[str]) -> list[str]:
    if order.verb == "WAIVE":
        return []
    locations = [order.location, order.dest, order.target_unit[2:] if order.target_unit else None]
    return [loc for loc in locations if loc and loc not in provinces]


def _unit_problem(power: str, order: Order, adjudicator: Adjudicator) -> tuple[IssueCode, str] | None:
    """The ordered unit must exist, be this power's, and be of the type written. Builds need no unit."""
    if order.verb in ("WAIVE", "B"):
        return None
    board = adjudicator.board()
    found = board.unit_in(order.province, dislodged=board.phase_type == "R")
    if found is None:
        return IssueCode.NO_SUCH_UNIT, f"There is no unit of yours in {order.province} to order."
    owner, unit = found
    if owner != power:
        return IssueCode.NOT_YOUR_UNIT, f"The unit in {order.province} is not yours."
    if unit[0] != order.unit_type:
        return IssueCode.WRONG_UNIT_TYPE, f"Your unit in {order.province} is {unit}, not {order.unit}."
    return None


def _suggestions(order: Order, legal: dict[str, list[str]]) -> list[str]:
    """Legal orders for the same unit, closest first: same destination, then same kind of order."""
    candidates = legal.get(order.province, [])

    def closeness(text: str) -> int:
        try:
            other = parse_order(text)
        except OrderSyntaxError:
            return -1
        return 2 * (order.dest is not None and other.dest == order.dest) + (other.verb == order.verb)

    ranked = sorted(candidates, key=closeness, reverse=True)   # stable: ties keep the adjudicator's order
    return ranked[:MAX_SUGGESTIONS]
