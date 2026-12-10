import pytest

from court.runner import run_in_turns, run_threads


class Seat:
    def __init__(self, steps):
        self.left, self.calls, self.waits = steps, 0, 0

    def step(self):
        self.calls += 1
        self.left -= 1
        return "finished" if self.left <= 0 else "waiting"

    def wait(self, seconds):
        self.waits += 1


def test_every_seat_gets_a_turn_each_round():
    a, b = Seat(3), Seat(1)
    run_in_turns({"A": a, "B": b})
    assert (a.calls, b.calls) == (3, 3)


def test_a_game_that_never_ends_is_reported():
    with pytest.raises(RuntimeError):
        run_in_turns({"A": Seat(10**9)}, max_rounds=5)


def test_threads_wait_between_steps_and_retry_after_errors():
    class Flaky(Seat):
        def step(self):
            if self.calls == 0:
                self.calls += 1
                raise ConnectionError("down")
            return super().step()
    seats = {"A": Seat(3), "B": Flaky(2)}
    out = run_threads(seats, sleep=lambda s: None, report=lambda m: None)
    assert out == {"A": "finished", "B": "finished"} and seats["A"].waits == 2
