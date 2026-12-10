"""Drive several seats until the game ends: one thread each, or in turns (tests, debugging).
Any object with step() and wait(seconds) will do: an LLM SeatAgent or a court AI seat."""
import threading
import time
from typing import Callable

from agents.domain.budget import BudgetExceeded
from agents.domain.seat import SeatAgent


def run_in_turns(agents: dict[str, SeatAgent], max_rounds: int = 1000) -> None:
    """Step every agent in turn until all are finished; nobody waits on events."""
    for _ in range(max_rounds):
        states = [a.step() for a in agents.values()]
        if all(s == "finished" for s in states):
            return
    raise RuntimeError(f"Game not finished after {max_rounds} rounds of turns")


def run_threads(agents: dict[str, SeatAgent], wait_seconds: int = 25, max_errors: int = 10,
                sleep: Callable[[float], None] = time.sleep, report: Callable[[str], None] = print) -> dict[str, str]:
    """One thread per seat. Stops everyone when the budget runs out. Returns each seat's outcome."""
    stop = threading.Event()
    outcome: dict[str, str] = {}

    def play(seat: str, agent: SeatAgent) -> None:
        errors = 0
        while not stop.is_set():
            try:
                state = agent.step()
                errors = 0
                if state == "finished":
                    outcome[seat] = "finished"
                    return
                if state == "waiting":
                    agent.wait(wait_seconds)
            except BudgetExceeded as e:
                outcome[seat] = f"budget: {e}"
                report(f"{seat}: budget cap reached, stopping every seat ({e})")
                stop.set()
                return
            except Exception as e:  # network or API failure: report, back off, try again
                errors += 1
                report(f"{seat}: error {errors}/{max_errors}: {e!r}")
                if errors >= max_errors:
                    outcome[seat] = f"gave up: {e!r}"
                    return
                sleep(min(2 ** errors, 60))
        outcome.setdefault(seat, "stopped")

    threads = [threading.Thread(target=play, args=(s, a), name=s, daemon=True) for s, a in agents.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return outcome
