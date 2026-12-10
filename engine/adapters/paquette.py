"""Adapter: the Adjudicator port on top of the `diplomacy` package (Paquette et al., DATC-compliant, AGPL-3.0).

The only module that imports `diplomacy`. It translates that package's vocabulary (error numbers, unit
strings with '*', lowercase locations) into the domain's, and never lets one of its exceptions escape.
"""
from diplomacy import Game
from diplomacy.utils.export import from_saved_game_format, to_saved_game_format
from diplomacy.utils import errors as E

from engine.domain.model import Accepted, Board, Dislodgement, IssueCode, OrderOutcome, Rejected, Resolution
from engine.domain.orders import OrderSyntaxError, parse_order

# adjudicator error -> (our code, our reason). Fields: {unit} {dest} {target} {order}
_TRANSLATION = {
    E.GAME_UNIT_CANT_MOVE_VIA_CONVOY_INTO_DEST: (IssueCode.NO_CONVOY_PATH, "{unit} cannot reach {dest}: they are not adjacent and no chain of fleets can convoy it."),
    E.GAME_IMPOSSIBLE_CONVOY: (IssueCode.NO_CONVOY_PATH, "{unit} cannot reach {dest}: no chain of fleets can convoy it."),
    E.GAME_BAD_CONVOY_MOVE_ORDER: (IssueCode.NO_CONVOY_PATH, "{unit} cannot be convoyed to {dest}."),
    E.GAME_CONVOY_THROUGH_NON_EXISTENT_UNIT: (IssueCode.NO_CONVOY_PATH, "{unit} cannot reach {dest}: a fleet on the route does not exist."),
    E.GAME_CONVOY_IMPROPER_UNIT: (IssueCode.NO_CONVOY_PATH, "{unit} cannot convoy: only a fleet at sea can convoy an army."),
    E.GAME_UNIT_CANT_CONVOY: (IssueCode.NO_CONVOY_PATH, "{unit} cannot convoy {target} to {dest}."),
    E.GAME_IMPROPER_CONVOY_ORDER: (IssueCode.NO_CONVOY_PATH, "{unit} cannot convoy {target} to {dest}."),
    E.GAME_IMPOSSIBLE_CONVOY_ORDER: (IssueCode.NO_CONVOY_PATH, "{unit} cannot convoy {target} to {dest}."),
    E.GAME_BAD_CONVOY_DESTINATION: (IssueCode.NO_CONVOY_PATH, "{target} cannot be convoyed to {dest}."),
    E.GAME_UNIT_CANT_BE_CONVOYED: (IssueCode.NO_CONVOY_PATH, "{target} cannot be convoyed: only armies can."),
    E.GAME_CONVOYING_UNIT_MUST_REACH_COST: (IssueCode.NOT_ADJACENT, "{unit} cannot reach {dest}: it is not adjacent."),
    E.GAME_UNIT_CANT_MOVE_INTO_DEST: (IssueCode.NOT_ADJACENT, "{unit} cannot move to {dest}: it is not adjacent for this type of unit."),
    E.GAME_BAD_MOVE_ORDER: (IssueCode.NOT_ADJACENT, "{unit} cannot move to {dest}."),
    E.GAME_MOVING_UNIT_CANT_RETURN: (IssueCode.NOT_ADJACENT, "{unit} cannot move to the province it is already in."),
    E.GAME_SUPPORTED_UNIT_CANT_REACH_DESTINATION: (IssueCode.SUPPORT_UNREACHABLE, "{target} cannot reach {dest}, so it cannot be supported there."),
    E.GAME_UNIT_CANT_PROVIDE_SUPPORT_TO_DEST: (IssueCode.SUPPORT_UNREACHABLE, "{unit} cannot support into {dest}: it could not move there itself."),
    E.GAME_UNIT_CANT_SUPPORT_ITSELF: (IssueCode.SUPPORT_UNREACHABLE, "{unit} cannot support itself."),
    E.GAME_IMPROPER_SUPPORT_ORDER: (IssueCode.SUPPORT_UNREACHABLE, "{unit} cannot give this support."),
    E.GAME_ORDER_RECIPIENT_DOES_NOT_EXIST: (IssueCode.NO_SUCH_UNIT, "There is no unit {target} to support or convoy."),
    E.GAME_INVALID_ORDER_NON_EXISTENT_UNIT: (IssueCode.NO_SUCH_UNIT, "There is no unit {target} to support or convoy."),
    E.GAME_INVALID_ORDER_RECIPIENT: (IssueCode.NO_SUCH_UNIT, "{target} is not a unit that can be supported or convoyed here."),
    E.GAME_UNKNOWN_COAST: (IssueCode.COAST_REQUIRED, "{order}: wrong or missing coast."),
    E.GAME_ARMY_CANT_CONVOY_TO_COAST: (IssueCode.COAST_REQUIRED, "An army cannot be sent to a specific coast."),
    E.GAME_INVALID_RETREAT: (IssueCode.RETREAT_NOT_ALLOWED, "{unit} cannot retreat to {dest}."),
    E.GAME_INVALID_RETREAT_DEST: (IssueCode.RETREAT_NOT_ALLOWED, "{unit} cannot retreat to {dest}."),
    E.GAME_BAD_RETREAT_ORDER: (IssueCode.RETREAT_NOT_ALLOWED, "{order} is not a valid retreat."),
    E.GAME_BAD_RETREAT: (IssueCode.RETREAT_NOT_ALLOWED, "{order} is not a valid retreat."),
    E.GAME_UNIT_NOT_IN_RETREAT: (IssueCode.RETREAT_NOT_ALLOWED, "{unit} was not dislodged."),
    E.GAME_BAD_ADJUSTMENT_ORDER: (IssueCode.BUILD_NOT_ALLOWED, "{order} is not allowed: builds go in an empty home centre you own, within your allowance."),
    E.GAME_BUILDS_IN_ALL_ALT_SITES: (IssueCode.BUILD_NOT_ALLOWED, "{order} is not allowed here."),
}
_BY_NUMBER = {err.code: v for err, v in _TRANSLATION.items()}
_FALLBACK_REASON = "{order} is not a legal order now."
_OUTCOMES = {"bounce": "bounced", "cut": "cut", "dislodged": "dislodged", "void": "void",
             "no convoy": "no_convoy", "disband": "disbanded"}
_OUTCOME_PRIORITY = ["dislodged", "disbanded", "no_convoy", "void", "bounced", "cut"]


class PaquetteAdjudicator:
    def __init__(self, game: Game):
        self._game = game
        self._possible: tuple[str, dict] | None = None      # (phase, every possible order): costly, fixed per phase

    @classmethod
    def new_game(cls, map_name: str = "standard") -> "PaquetteAdjudicator":
        return cls(Game(map_name=map_name))

    # --- Adjudicator port -------------------------------------------------
    def provinces(self) -> set[str]:
        return {loc.upper() for loc in self._game.map.locs}

    def board(self) -> Board:
        units, dislodged = {}, {}
        for name, power in self._game.powers.items():
            units[name] = [u for u in power.units if not u.startswith("*")]
            dislodged[name] = [u[1:] for u in power.units if u.startswith("*")] + list(power.retreats)
        return Board(phase=self._game.get_current_phase(), units=units,
                     centres={n: list(p.centers) for n, p in self._game.powers.items()},
                     dislodged={n: sorted(set(d)) for n, d in dislodged.items() if d})

    def validate(self, power: str, order_text: str) -> Accepted | Rejected:
        saved = self.current_orders(power)
        try:
            self._game.clear_orders(power)
            self._game.error = []
            self._game.set_orders(power, [order_text])
            accepted = self._game.get_orders(power)
            errors = list(self._game.error)
        except Exception:   # the package can crash on orders it does not expect; that is a rejection, not our crash
            accepted, errors = [], []
        finally:
            self._game.clear_orders(power)
            if saved:
                self._game.set_orders(power, saved)
        if accepted:
            return Accepted(accepted[0])
        if order_text == "WAIVE" and not errors and self.board().phase_type == "A":
            return Accepted("WAIVE")   # the package accepts a waive but does not list it among the orders
        return _translate(errors, order_text)

    def legal_orders(self, power: str) -> dict[str, list[str]]:
        phase = self._game.get_current_phase()
        if self._possible is None or self._possible[0] != phase:
            self._possible = (phase, self._game.get_all_possible_orders())
        possible = self._possible[1]
        legal: dict[str, list[str]] = {}
        for loc in self._game.get_orderable_locations(power):
            legal.setdefault(loc[:3].upper(), []).extend(possible.get(loc, []))
        return legal

    def resolve(self) -> Resolution:
        before = self.board()
        submitted = {p: self.current_orders(p) for p in self._game.powers}
        self._game.process()
        results = self._game.get_phase_history()[-1].results
        orders = {p: _outcomes(p, submitted[p], before, results) for p in self._game.powers}
        dislodged = []
        if self._game.get_current_phase().endswith("R"):
            owner = {u[2:5]: p for p, us in before.units.items() for u in us}
            for unit, attacker_from in self._game.dislodged.items():
                dislodged.append(Dislodgement(unit=unit, power=owner.get(unit[2:5]), attacker_from=attacker_from[:3],
                                              attacker_power=owner.get(attacker_from[:3])))
        return Resolution(phase=before.phase, orders=orders, dislodged=dislodged, board_after=self.board())

    # --- order book (used by the engine service) ---------------------------
    def set_orders(self, power: str, orders: list[str]) -> None:
        self._game.clear_orders(power)
        if orders:
            self._game.set_orders(power, orders)

    def current_orders(self, power: str) -> list[str]:
        return list(self._game.get_orders(power))

    def home_centres(self, power: str) -> list[str]:
        return list(self._game.map.homes.get(power, []))

    def builds_owed(self, power: str) -> int:
        """Adjustment phases: positive = builds allowed, negative = disbands owed. 0 otherwise."""
        if self.board().phase_type != "A":
            return 0
        p = self._game.powers[power]
        return len(p.centers) - len(p.units)

    def snapshot(self) -> dict:
        """JSON-safe copy of the whole game, current orders included."""
        return to_saved_game_format(self._game)

    @classmethod
    def from_snapshot(cls, snapshot: dict) -> "PaquetteAdjudicator":
        return cls(from_saved_game_format(snapshot))

    def describe_map(self) -> dict:
        m = self._game.map
        kinds = {"LAND": "land", "WATER": "sea", "COAST": "coast", "PORT": "coast"}
        bases = sorted({loc.upper()[:3] for loc in m.locs})
        names = {code.upper(): full.title() for full, code in m.loc_name.items()}
        provinces = []
        for p in bases:
            coasts = sorted(c for c in (x.upper() for x in m.find_coasts(p)) if "/" in c)
            fleet_from = coasts or [p]
            provinces.append({
                "id": p, "name": names.get(p, p),
                "kind": kinds.get(m.area_type(p), "land"), "supply_centre": p in m.scs, "coasts": coasts,
                "army_adjacent": [d for d in bases if d != p and m.abuts("A", p, "-", d)],
                "fleet_adjacent": sorted({d[:3] for src in fleet_from for d in self.provinces()
                                          if d[:3] != p and m.abuts("F", src, "-", d)}),
            })
        powers = [{"power": pw, "home_centres": sorted(m.homes.get(pw, []))} for pw in m.powers]
        return {"id": m.name, "provinces": provinces, "powers": powers}

    # --- test and scenario set-up -------------------------------------------
    def place_units(self, units_by_power: dict[str, list[str]]) -> None:
        for power, units in units_by_power.items():
            self._game.set_units(power, units)


def _outcomes(power: str, orders: list[str], before: Board, results: dict) -> list[OrderOutcome]:
    out, ordered = [], set()
    for text in orders:
        unit = " ".join(text.split()[:2])
        ordered.add(unit[2:5])
        out.append(OrderOutcome(text, _outcome(results.get(unit, []))))
    pool = before.dislodged.get(power, []) if before.phase_type == "R" else before.units.get(power, [])
    for unit in pool:
        if unit[2:5] not in ordered and before.phase_type == "M":
            out.append(OrderOutcome(f"{unit} H", _outcome(results.get(unit, [])), implicit=True))
    return out


def _outcome(codes: list) -> str:
    messages = [getattr(c, "message", str(c)) for c in codes]
    names = {_OUTCOMES.get(m, "void") for m in messages if m}       # an empty result code means it happened
    return next((n for n in _OUTCOME_PRIORITY if n in names), "succeeded")


def _translate(errors: list, order_text: str) -> Rejected:
    fields = {"order": order_text, "unit": "", "dest": "", "target": ""}
    try:
        o = parse_order(order_text)
        fields.update(unit=o.unit, dest=o.dest or "", target=o.target_unit or "")
    except OrderSyntaxError:
        pass
    for err in errors:
        known = _BY_NUMBER.get(getattr(err, "code", None))
        if known:
            code, template = known
            return Rejected(code, template.format(**fields))
    return Rejected(IssueCode.ILLEGAL_ORDER, _FALLBACK_REASON.format(**fields))
