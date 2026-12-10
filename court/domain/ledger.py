"""Trust from facts: commitment verdicts and acts of the engine, never from words."""
from dataclasses import dataclass, field

WEIGHTS = {"kept": 0.05, "broken": -0.5,
           "attacked_unit": -0.2, "moved_into_territory": -0.15, "dislodged_unit": -0.3, "captured_centre": -0.4,
           "supported_foreign_unit": 0.15}
LEVELS = [(0.35, "Ally"), (0.1, "Friendly"), (-0.1, "Neutral"), (-0.35, "Suspicious")]   # below: Enemy


@dataclass
class Ledger:
    me: str
    half_life: float
    scores: dict[str, float] = field(default_factory=dict)
    start: dict[str, float] | None = None

    def __post_init__(self):
        if self.start:
            self.scores = {**self.start, **self.scores}
            self.start = None

    def _add(self, other: str | None, delta: float) -> None:
        if other and other != self.me:
            self.scores[other] = max(-1.0, min(1.0, self.scores.get(other, 0.0) + delta))

    def verdict(self, by: str, verdict: str) -> None:
        if verdict in ("kept", "broken"):
            self._add(by, WEIGHTS[verdict])

    def act(self, act: dict) -> None:
        kind = act.get("type")
        if kind == "supported_foreign_unit":
            if act.get("beneficiary") == self.me:
                self._add(act.get("by"), WEIGHTS[kind])
        elif kind in WEIGHTS and act.get("against") == self.me:
            self._add(act.get("by"), WEIGHTS[kind])

    def decay(self, phases: int = 1) -> None:
        f = 0.5 ** (phases / self.half_life)
        self.scores = {k: v * f for k, v in self.scores.items()}

    def score(self, other: str) -> float:
        return self.scores.get(other, 0.0)

    def stance(self, other: str) -> str:
        s = self.score(other)
        return next((name for floor, name in LEVELS if s >= floor), "Enemy")

    def to_dict(self) -> dict:
        return {"me": self.me, "half_life": self.half_life, "scores": dict(self.scores)}

    @classmethod
    def from_dict(cls, d: dict) -> "Ledger":
        return cls(me=d["me"], half_life=d["half_life"], scores=dict(d["scores"]))
