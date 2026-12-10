"""Secret ambitions as typed board conditions, graded by the engine. Same Condition shape as docs/api/openapi.yaml.

A history is the list of supply-centre ownerships at the end of each winter played, oldest first:
[{power: [centres]}, ...]. The last entry is "now".
"""
import operator
from dataclasses import dataclass
from typing import Callable

Centres = dict[str, list[str]]
History = list[Centres]

_OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}


class InvalidCondition(ValueError):
    """A condition that cannot be checked: refused when the game is created, never at grading time."""


@dataclass(frozen=True)
class Condition:
    check: Callable[[str, History], bool]
    spec: dict

    def __call__(self, power: str, history: History) -> bool:
        return self.check(power, history)

    @staticmethod
    def from_dict(d: dict) -> "Condition":
        kind = d.get("type")
        build = _BUILDERS.get(kind)
        if build is None:
            raise InvalidCondition(f"Unknown condition type: {kind!r}")
        return Condition(build(d), d)


@dataclass(frozen=True)
class Ambition:
    kind: str
    text: str
    full: Condition
    partial: Condition | None = None

    @staticmethod
    def from_dict(d: dict) -> "Ambition":
        return Ambition(kind=d["kind"], text=d["text"], full=Condition.from_dict(d["full"]),
                        partial=Condition.from_dict(d["partial"]) if d.get("partial") else None)


def grade(ambition: Ambition, power: str, history: History) -> str:
    if ambition.full(power, history):
        return "full"
    if ambition.partial and ambition.partial(power, history):
        return "partial"
    return "failed"


def grades_by_year(ambition: Ambition, power: str, winters: dict[int, Centres]) -> dict[int, str]:
    years = sorted(winters)
    return {y: grade(ambition, power, [winters[x] for x in years[: i + 1]]) for i, y in enumerate(years)}


# --- builders: each checks its own fields, then returns the test -----------------

def _need(d: dict, key: str, kind=None):
    if key not in d or (kind and not isinstance(d[key], kind)):
        raise InvalidCondition(f"{d.get('type')}: '{key}' is required")
    return d[key]


def _provinces(d: dict) -> set[str]:
    p = _need(d, "provinces", list)
    if not p:
        raise InvalidCondition(f"{d['type']}: 'provinces' is empty")
    return set(p)


def _now(history: History) -> Centres:
    return history[-1] if history else {}


def _hold_all(d):
    want = _provinces(d)
    return lambda power, h: want <= set(_now(h).get(power, []))


def _hold_at_least(d):
    want, n = _provinces(d), _need(d, "n", int)
    return lambda power, h: len(want & set(_now(h).get(power, []))) >= n


def _centres_at_least(d):
    n = _need(d, "n", int)
    return lambda power, h: len(_now(h).get(power, [])) >= n


def _centres_vs(d):
    other, op = _need(d, "other", str), _need(d, "op", str)
    if op not in _OPS:
        raise InvalidCondition(f"centres_vs: unknown op {op!r}")
    return lambda power, h: _OPS[op](len(_now(h).get(power, [])), len(_now(h).get(other, [])))


def _max_centres_any(d):
    n = _need(d, "n", int)
    return lambda power, h: all(len(c) <= n for c in _now(h).values())


def _held_every_winter(d):
    want = _provinces(d)
    return lambda power, h: bool(h) and all(want <= set(w.get(power, [])) for w in h)


def _combinator(combine):
    def build(d):
        parts = [Condition.from_dict(c) for c in _need(d, "conditions", list)]
        if not parts:
            raise InvalidCondition(f"{d['type']}: 'conditions' is empty")
        return lambda power, h: combine(c(power, h) for c in parts)
    return build


_BUILDERS = {
    "hold_all": _hold_all,
    "hold_at_least": _hold_at_least,
    "centres_at_least": _centres_at_least,
    "centres_vs": _centres_vs,
    "max_centres_any": _max_centres_any,
    "held_every_winter": _held_every_winter,
    "all_of": _combinator(all),
    "any_of": _combinator(any),
}
