"""The engine service: the internal interface the API service calls (docs/adr-001-architecture.md).

Speaks in seats; maps them to powers inside. Depends on the Adjudicator port only, never on an adapter:
engine/wiring.py composes it with a concrete adjudicator.
"""
from dataclasses import asdict, dataclass, field

from engine.domain.acts import derive_acts
from engine.domain.ambitions import Ambition, grades_by_year
from engine.domain.checking import check_orders
from engine.domain.commitments import judge as judge_commitment
from engine.domain.model import Act, Board, OrderCheck, OrderOutcome
from engine.domain.ports import Adjudicator, AdjudicatorFactory


class UnknownSeat(LookupError):
    pass


class SimulationRefused(ValueError):
    def __init__(self, checks: dict[str, OrderCheck]):
        super().__init__("simulation refused: " + ", ".join(sorted(checks)))
        self.checks = checks


class SubmitRefused(ValueError):
    def __init__(self, check: OrderCheck):
        super().__init__("order set refused: at least one order is invalid")
        self.check = check


@dataclass(frozen=True)
class SeatSetup:
    seat: str
    power: str
    briefing: str = ""
    ambition: dict | None = None


@dataclass(frozen=True)
class BoardFact:
    units: list[str]
    centres: list[str]
    observed_at: str
    source: str = "direct"
    reliability: str = "certain"


@dataclass(frozen=True)
class Me:
    power: str
    units: list[str]
    centres: list[str]
    home_centres: list[str]
    builds_allowed: int
    briefing: str
    orders_submitted: bool


@dataclass(frozen=True)
class View:
    seat: str
    phase: str
    me: Me
    public_briefing: str
    board: dict[str, BoardFact]


@dataclass(frozen=True)
class SeatOrders:
    defaulted: bool
    orders: list[OrderOutcome]


@dataclass(frozen=True)
class PhaseResult:
    phase: str
    orders: dict[str, SeatOrders]
    dislodged: list[dict]
    centres_after: dict[str, list[str]]
    eliminated: list[str]


@dataclass(frozen=True)
class AmbitionStatus:
    seat: str
    kind: str
    text: str
    grades: dict[int, str]


@dataclass(frozen=True)
class SeatStatus:
    seat: str
    power: str
    eliminated: bool
    has_orders: bool


@dataclass(frozen=True)
class Status:
    phase: str
    seats: list[SeatStatus]
    centres: dict[str, list[str]]


@dataclass
class _Snapshot:
    adjudicator: dict
    acts: int
    winters: list[int]


@dataclass
class _PhaseRecord:
    """What a resolved phase looked like: the board at its start and every power's orders, default holds included."""
    units: dict[str, list[str]]
    centres: dict[str, list[str]]
    orders: dict[str, list[str]]


@dataclass
class RulesEngine:
    factory: AdjudicatorFactory
    map_name: str
    seats: list[SeatSetup]
    public_briefing: str
    adjudicator: Adjudicator
    acts_log: list[Act] = field(default_factory=list)
    winters: dict[int, dict[str, list[str]]] = field(default_factory=dict)
    snapshots: dict[str, _Snapshot] = field(default_factory=dict)
    submitted_orders: dict[str, list[str]] = field(default_factory=dict)
    records: dict[str, _PhaseRecord] = field(default_factory=dict)

    # --- creation -----------------------------------------------------------
    @classmethod
    def create(cls, factory: AdjudicatorFactory, map_name: str, seats: list[dict], public_briefing: str = "") -> "RulesEngine":
        adjudicator = factory.new_game(map_name)
        setups = [SeatSetup(**s) for s in seats]
        powers = set(adjudicator.board().units)
        for s in setups:
            if s.power not in powers:
                raise UnknownSeat(f"Seat {s.seat}: no power {s.power!r} on map {map_name!r}")
            if s.ambition:
                Ambition.from_dict(s.ambition)          # refuse an invalid ambition now, not at grading time
        engine = cls(factory, map_name, setups, public_briefing, adjudicator)
        engine._take_snapshot()
        return engine

    # --- reading ------------------------------------------------------------
    def view(self, seat: str) -> View:
        s = self._seat(seat)
        board = self.adjudicator.board()
        me = Me(power=s.power, units=list(board.units.get(s.power, [])), centres=list(board.centres.get(s.power, [])),
                home_centres=self.adjudicator.home_centres(s.power), builds_allowed=self.adjudicator.builds_owed(s.power),
                briefing=s.briefing, orders_submitted=seat in self.submitted_orders)
        facts = {p: BoardFact(units=list(board.units.get(p, [])), centres=list(board.centres.get(p, [])), observed_at=board.phase)
                 for p in board.units}
        return View(seat=seat, phase=board.phase, me=me, public_briefing=self.public_briefing, board=facts)

    def legal_orders(self, seat: str) -> dict[str, list[str]]:
        return self.adjudicator.legal_orders(self._seat(seat).power)

    def check(self, seat: str, orders: list[str]) -> OrderCheck:
        return check_orders(self._seat(seat).power, orders, self.adjudicator)

    def submitted(self, seat: str) -> list[str]:
        self._seat(seat)
        return list(self.submitted_orders.get(seat, []))

    def status(self) -> Status:
        board = self.adjudicator.board()
        seats = [SeatStatus(seat=s.seat, power=s.power,
                            eliminated=not board.units.get(s.power) and not board.centres.get(s.power),
                            has_orders=bool(self.adjudicator.legal_orders(s.power))) for s in self.seats]
        return Status(phase=board.phase, seats=seats, centres={p: list(c) for p, c in board.centres.items()})

    def phases(self) -> list[str]:
        """Phases started so far, oldest first (each has a snapshot to fork from)."""
        return list(self.snapshots)

    def acts(self) -> list[Act]:
        return list(self.acts_log)

    def ambition(self, seat: str) -> AmbitionStatus | None:
        s = self._seat(seat)
        if not s.ambition:
            return None
        a = Ambition.from_dict(s.ambition)
        return AmbitionStatus(seat=seat, kind=a.kind, text=a.text, grades=grades_by_year(a, s.power, self.winters))

    # --- acting -------------------------------------------------------------
    def submit(self, seat: str, orders: list[str]) -> OrderCheck:
        check = self.check(seat, orders)
        if not check.valid:
            raise SubmitRefused(check)
        normalised = [v.normalised for v in check.verdicts]
        self.adjudicator.set_orders(self._seat(seat).power, normalised)
        self.submitted_orders[seat] = normalised
        return check

    def adjudicate(self) -> PhaseResult:
        before = self.adjudicator.board()
        had_orders = {s.seat: bool(self.adjudicator.legal_orders(s.power)) for s in self.seats}
        resolution = self.adjudicator.resolve()
        to_seat = self._power_to_seat()

        new_acts = derive_acts(before, resolution)
        self.acts_log.extend(_rename(a, to_seat) for a in new_acts)
        if resolution.phase.startswith("F") and not resolution.board_after.phase.startswith("F"):
            self.winters[int(resolution.phase[1:5])] = {p: list(c) for p, c in resolution.board_after.centres.items()}

        self.records[resolution.phase] = _PhaseRecord(
            units={p: list(u) for p, u in before.units.items()}, centres={p: list(c) for p, c in before.centres.items()},
            orders={p: [o.order for o in outs] for p, outs in resolution.orders.items()})
        after = resolution.board_after
        result = PhaseResult(
            phase=resolution.phase,
            orders={s.seat: SeatOrders(defaulted=had_orders[s.seat] and s.seat not in self.submitted_orders,
                                       orders=resolution.orders.get(s.power, [])) for s in self.seats},
            dislodged=[{"unit": d.unit, "seat": to_seat.get(d.power, d.power), "from": d.attacker_from} for d in resolution.dislodged],
            centres_after={p: list(c) for p, c in after.centres.items()},
            eliminated=[to_seat.get(a.by, a.by) for a in new_acts if a.type == "eliminated"],
        )
        self.submitted_orders = {}
        self._take_snapshot()
        return result

    # --- commitments and what-if (ADR-002) ------------------------------------
    def judge(self, phase: str, commitments: list[dict]) -> list[dict]:
        """Verdict for each {id, term, toward} on a resolved phase. Seats in, verdicts out."""
        record = self.records[phase]
        board = Board(phase=phase, units=record.units, centres=record.centres)
        out = []
        for c in commitments:
            by = self._seat(c["term"]["by"]).power
            toward = self._seat(c["toward"]).power if c.get("toward") else None
            out.append({"id": c["id"], "verdict": judge_commitment(c["term"], by, toward, record.orders.get(by, []), board)})
        return out

    def simulate(self, orders_by_seat: dict[str, list[str]]) -> PhaseResult:
        """Adjudicate hypothetical orders on a copy. Orders already stored by seats are private and ignored."""
        checks = {seat: self.check(seat, orders) for seat, orders in orders_by_seat.items()}
        refused = {seat: c for seat, c in checks.items() if not c.valid}
        if refused:
            raise SimulationRefused(refused)
        copy = RulesEngine(self.factory, self.map_name, list(self.seats), self.public_briefing,
                           self.factory.from_snapshot(self.adjudicator.snapshot()))
        for s in self.seats:
            copy.adjudicator.set_orders(s.power, [])
        for seat, check in checks.items():
            copy.adjudicator.set_orders(self._seat(seat).power, [v.normalised for v in check.verdicts])
            copy.submitted_orders[seat] = [v.normalised for v in check.verdicts]
        return copy.adjudicate()

    # --- snapshots, forks, persistence -------------------------------------
    def fork(self, phase: str) -> "RulesEngine":
        snap = self.snapshots[phase]
        return RulesEngine(self.factory, self.map_name, list(self.seats), self.public_briefing,
                           self.factory.from_snapshot(snap.adjudicator), acts_log=self.acts_log[:snap.acts],
                           winters={y: self.winters[y] for y in snap.winters},
                           snapshots={p: s for p, s in self.snapshots.items() if _before_or_at(p, phase, self.snapshots)})

    def to_dict(self) -> dict:
        return {"map_name": self.map_name, "seats": [asdict(s) for s in self.seats], "public_briefing": self.public_briefing,
                "adjudicator": self.adjudicator.snapshot(), "acts": [asdict(a) for a in self.acts_log],
                "winters": {str(y): c for y, c in self.winters.items()},
                "snapshots": {p: asdict(s) for p, s in self.snapshots.items()},
                "submitted": self.submitted_orders,
                "records": {p: asdict(r) for p, r in self.records.items()}}

    @classmethod
    def from_dict(cls, factory: AdjudicatorFactory, d: dict) -> "RulesEngine":
        return cls(factory, d["map_name"], [SeatSetup(**s) for s in d["seats"]], d["public_briefing"],
                   factory.from_snapshot(d["adjudicator"]), acts_log=[Act(**a) for a in d["acts"]],
                   winters={int(y): c for y, c in d["winters"].items()},
                   snapshots={p: _Snapshot(**s) for p, s in d["snapshots"].items()},
                   submitted_orders={k: list(v) for k, v in d["submitted"].items()},
                   records={p: _PhaseRecord(**r) for p, r in d.get("records", {}).items()})

    # --- internals ------------------------------------------------------------
    def _seat(self, seat: str) -> SeatSetup:
        for s in self.seats:
            if s.seat == seat:
                return s
        raise UnknownSeat(f"No seat {seat!r} in this game")

    def _power_to_seat(self) -> dict[str, str]:
        return {s.power: s.seat for s in self.seats}

    def _take_snapshot(self) -> None:
        phase = self.adjudicator.board().phase
        self.snapshots[phase] = _Snapshot(self.adjudicator.snapshot(), len(self.acts_log), sorted(self.winters))


def _rename(act: Act, to_seat: dict[str, str]) -> Act:
    def seat(p):
        return to_seat.get(p, p) if p else p
    return Act(**(asdict(act) | {"by": seat(act.by), "against": seat(act.against), "beneficiary": seat(act.beneficiary)}))


def _before_or_at(phase: str, limit: str, snapshots: dict) -> bool:
    order = list(snapshots)            # insertion order = order of play
    return order.index(phase) <= order.index(limit)
