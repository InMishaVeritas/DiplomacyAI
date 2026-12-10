"""Domain vocabulary shared by the engine: board, verdicts, issue codes. No adjudicator, no I/O."""
from dataclasses import dataclass, field
from enum import StrEnum


class IssueCode(StrEnum):
    """Why an order is refused. Same values as OrderIssueCode in docs/api/openapi.yaml."""
    BAD_SYNTAX = "BAD_SYNTAX"
    UNKNOWN_PROVINCE = "UNKNOWN_PROVINCE"
    NO_SUCH_UNIT = "NO_SUCH_UNIT"
    NOT_YOUR_UNIT = "NOT_YOUR_UNIT"
    DUPLICATE_UNIT = "DUPLICATE_UNIT"
    NOT_ADJACENT = "NOT_ADJACENT"
    NO_CONVOY_PATH = "NO_CONVOY_PATH"
    COAST_REQUIRED = "COAST_REQUIRED"
    WRONG_UNIT_TYPE = "WRONG_UNIT_TYPE"
    SUPPORT_UNREACHABLE = "SUPPORT_UNREACHABLE"
    WRONG_PHASE_TYPE = "WRONG_PHASE_TYPE"
    BUILD_NOT_ALLOWED = "BUILD_NOT_ALLOWED"
    TOO_MANY_ADJUSTMENTS = "TOO_MANY_ADJUSTMENTS"
    RETREAT_NOT_ALLOWED = "RETREAT_NOT_ALLOWED"
    ILLEGAL_ORDER = "ILLEGAL_ORDER"          # refused for a reason not classified above


@dataclass(frozen=True)
class Board:
    """Where everything stands at the start of a phase. Units as 'A ROM' / 'F STP/SC'."""
    phase: str
    units: dict[str, list[str]]
    centres: dict[str, list[str]]
    dislodged: dict[str, list[str]] = field(default_factory=dict)

    @property
    def phase_type(self) -> str:
        """'M' movement, 'R' retreats, 'A' adjustments."""
        return self.phase[-1]

    def unit_in(self, province: str, *, dislodged: bool = False) -> tuple[str, str] | None:
        """(power, unit) of the unit in a province, whatever its coast, or None."""
        where = self.dislodged if dislodged else self.units
        for power, units in where.items():
            for unit in units:
                if unit[2:5] == province:
                    return power, unit
        return None


@dataclass(frozen=True)
class Accepted:
    normalised: str


@dataclass(frozen=True)
class Rejected:
    code: IssueCode
    reason: str


@dataclass(frozen=True)
class Verdict:
    order: str
    ok: bool
    normalised: str | None = None
    code: IssueCode | None = None
    reason: str = ""
    suggestions: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OrderCheck:
    phase: str
    verdicts: list[Verdict]
    units_without_order: list[str]

    @property
    def valid(self) -> bool:
        return all(v.ok for v in self.verdicts)


@dataclass(frozen=True)
class OrderOutcome:
    order: str
    outcome: str            # succeeded bounced cut dislodged void no_convoy disbanded
    implicit: bool = False  # a unit with no order, holding by default


@dataclass(frozen=True)
class Dislodgement:
    unit: str
    power: str
    attacker_from: str
    attacker_power: str | None


@dataclass(frozen=True)
class Resolution:
    phase: str
    orders: dict[str, list[OrderOutcome]]
    dislodged: list[Dislodgement]
    board_after: Board


@dataclass(frozen=True)
class Act:
    id: str
    phase: str
    type: str
    by: str
    against: str | None = None
    province: str | None = None
    order: str | None = None
    beneficiary: str | None = None
    outcome: str | None = None
