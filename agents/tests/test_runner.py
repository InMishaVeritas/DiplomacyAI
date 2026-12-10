from agents.domain.budget import BudgetExceeded
from agents.runner import run_in_turns, run_threads


class Agent:
    def __init__(self, script):
        self.script, self.waits = list(script), 0

    def step(self):
        s = self.script.pop(0)
        if isinstance(s, Exception):
            raise s
        return s

    def wait(self, seconds):
        self.waits += 1


def test_threads_play_until_finished_and_wait_between_steps():
    a, b = Agent(["acted", "waiting", "finished"]), Agent(["finished"])
    assert run_threads({"A": a, "B": b}, sleep=lambda s: None, report=lambda m: None) == {"A": "finished", "B": "finished"}
    assert a.waits == 1


def test_errors_are_retried_then_given_up():
    a = Agent([ConnectionError("x"), "finished"])
    b = Agent([ConnectionError("y")] * 3)
    out = run_threads({"A": a, "B": b}, max_errors=3, sleep=lambda s: None, report=lambda m: None)
    assert out["A"] == "finished" and out["B"].startswith("gave up")


def test_the_budget_stops_every_seat():
    a = Agent([BudgetExceeded("cap")])
    b = Agent(["waiting"] * 10_000)
    out = run_threads({"A": a, "B": b}, sleep=lambda s: None, report=lambda m: None)
    assert out["A"].startswith("budget") and out["B"] in ("stopped", "finished")


def test_turns_end_when_all_are_finished():
    a, b = Agent(["acted", "finished", "finished"]), Agent(["finished", "finished", "finished"])
    run_in_turns({"A": a, "B": b})
    assert a.script == ["finished"]
