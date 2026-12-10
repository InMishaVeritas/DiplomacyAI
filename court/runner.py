"""Drive seats until the game ends: in turns (tests) or one thread each (live). A seat is anything with
step() -> finished | acted | waiting, and wait(seconds)."""
import threading
import time
from typing import Callable


def run_in_turns(seats: dict, max_rounds: int = 1000) -> None:
    for _ in range(max_rounds):
        states = [s.step() for s in seats.values()]          # every seat, every round
        if all(state == "finished" for state in states):
            return
    raise RuntimeError(f"Game not finished after {max_rounds} rounds of turns")


def run_threads(seats: dict, wait_seconds: int = 25, max_errors: int = 10,
                sleep: Callable[[float], None] = time.sleep, report: Callable[[str], None] = print) -> dict[str, str]:
    outcome: dict[str, str] = {}

    def play(name: str, seat) -> None:
        errors = 0
        while True:
            try:
                state = seat.step()
                errors = 0
                if state == "finished":
                    outcome[name] = "finished"
                    return
                if state == "waiting":
                    seat.wait(wait_seconds)
            except Exception as e:  # network or API failure: report, back off, try again
                errors += 1
                report(f"{name}: error {errors}/{max_errors}: {e!r}")
                if errors >= max_errors:
                    outcome[name] = f"gave up: {e!r}"
                    return
                sleep(min(2 ** errors, 60))

    threads = [threading.Thread(target=play, args=(n, s), name=n, daemon=True) for n, s in seats.items()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return outcome
