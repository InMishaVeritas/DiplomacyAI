"""Phase names in words for people: S1901M → "Spring 1901", F1901R → "Autumn 1901 (retreats)"."""
import re

_PHASE = re.compile(r"^([SFW])(\d{4})([MRA])$")
_SEASONS = {"S": "Spring", "F": "Autumn", "W": "Winter"}
_STEPS = {"M": "", "R": " (retreats)", "A": " (builds)"}


def season(phase: str) -> str:
    m = _PHASE.match(phase or "")
    if not m:
        return phase or ""
    return f"{_SEASONS[m[1]]} {m[2]}{_STEPS[m[3]]}"
