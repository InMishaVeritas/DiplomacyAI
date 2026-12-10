"""Spending cap shared by every seat of a run."""
import threading


class BudgetExceeded(RuntimeError):
    pass


class CostMeter:
    def __init__(self, cap_usd: float | None):
        self.cap = cap_usd
        self.spent = 0.0
        self._lock = threading.Lock()

    def add(self, usd: float) -> None:
        with self._lock:
            self.spent += usd
        self.check()

    def check(self) -> None:
        if self.cap is not None and self.spent > self.cap:
            raise BudgetExceeded(f"Spent ${self.spent:.3f}, cap ${self.cap:.2f}")


class OutOfCredit(BudgetExceeded):
    """The model provider refuses calls for lack of credit: the run must stop, not play on without a model."""
