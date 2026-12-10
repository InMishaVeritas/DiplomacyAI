"""A ruler's character as numbers: what the court AI decides with, and what the voice later speaks from."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Personality:
    risk: float = 0.5                 # 0 cautious .. 1 reckless: how much a gamble must pay to be taken
    word: float = 0.7                 # 0 liar .. 1 keeps every promise
    aggression: float = 0.5           # 0 defends .. 1 expands
    grudge_half_life: float = 4.0     # phases for a grievance to halve
    targets: dict[str, float] = field(default_factory=dict)   # province -> extra value (the ambition's places)

    @classmethod
    def from_dict(cls, d: dict) -> "Personality":
        p = cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        for name in ("risk", "word", "aggression"):
            if not 0.0 <= getattr(p, name) <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if p.grudge_half_life <= 0:
            raise ValueError("grudge_half_life must be positive")
        return p
