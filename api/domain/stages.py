"""The clock of one phase: negotiation rounds, then orders, then adjudication.

With negotiation_rounds 0 a phase is one season-long stage ("orders"): seats talk and order at once, and the
phase resolves when all are ready. Rounds remain for parity runs with the Step 0/1 harness.

Pure: the current time is always passed in, never read. The API service decides what to do on each step
(emit events, ask the engine to adjudicate); this module only says which step comes next and when.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta


class WrongStage(ValueError):
    pass


class AlreadyReady(ValueError):
    pass


@dataclass(frozen=True)
class Rules:
    negotiation_rounds: int = 2
    negotiation_round_seconds: int = 0      # 0 = no deadline: wait until every seat is ready
    orders_seconds: int = 0


@dataclass(frozen=True)
class PhaseClock:
    phase: str
    stage: str                       # negotiation | orders | resolved
    round: int | None
    ready: frozenset[str]
    deadline: datetime | None
    warning_sent: bool = False

    def warned(self) -> "PhaseClock":
        return replace(self, warning_sent=True)


def _deadline(now: datetime, seconds: int) -> datetime | None:
    return now + timedelta(seconds=seconds) if seconds > 0 else None


def _orders_stage(phase: str, rules: Rules, now: datetime) -> PhaseClock:
    return PhaseClock(phase, "orders", None, frozenset(), _deadline(now, rules.orders_seconds))


def open_phase(phase: str, rules: Rules, now: datetime) -> PhaseClock:
    if phase.endswith("M") and rules.negotiation_rounds > 0:
        return PhaseClock(phase, "negotiation", 1, frozenset(), _deadline(now, rules.negotiation_round_seconds))
    return _orders_stage(phase, rules, now)


def mark_ready(clock: PhaseClock, seat: str, stage: str, round: int | None) -> PhaseClock:
    if stage != clock.stage or (stage == "negotiation" and round != clock.round):
        raise WrongStage(f"Current stage is {clock.stage}" + (f" round {clock.round}" if clock.round else ""))
    if seat in clock.ready:
        raise AlreadyReady(f"{seat} is already ready for this stage")
    return replace(clock, ready=clock.ready | {seat})


def unready(clock: PhaseClock, seats: set[str]) -> PhaseClock:
    """Take seats back out of the ready set: their stage is open to them again (a deal they just sealed)."""
    return replace(clock, ready=clock.ready - set(seats))


def is_due(clock: PhaseClock, expected: set[str], now: datetime) -> bool:
    if clock.stage == "resolved":
        return False
    if expected <= clock.ready:
        return True
    return clock.deadline is not None and now >= clock.deadline


def advance(clock: PhaseClock, rules: Rules, now: datetime) -> tuple[PhaseClock, str]:
    """Close the current stage. Returns the new clock and the step: round_started | orders_started | adjudicate."""
    if clock.stage == "negotiation" and clock.round < rules.negotiation_rounds:
        return PhaseClock(clock.phase, "negotiation", clock.round + 1, frozenset(),
                          _deadline(now, rules.negotiation_round_seconds)), "round_started"
    if clock.stage == "negotiation":
        return _orders_stage(clock.phase, rules, now), "orders_started"
    if clock.stage == "orders":
        return replace(clock, stage="resolved", deadline=None), "adjudicate"
    raise WrongStage(f"Phase {clock.phase} is already resolved")


def needs_warning(clock: PhaseClock, now: datetime, window_seconds: int) -> bool:
    return (clock.deadline is not None and not clock.warning_sent
            and now >= clock.deadline - timedelta(seconds=window_seconds) and clock.stage != "resolved")
