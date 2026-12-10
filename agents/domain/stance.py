"""The agent's standing view of the game: its current goals and how it regards each other ruler.

Restated by the model at the end of each reflection, in a small block it is asked to write:

    GOALS:
    - ...
    RELATIONSHIPS: AUSTRIA=Ally, FRANCE=Neutral

Anything missing keeps its previous value. Levels follow the Step 0/1 harness, so reports stay comparable.
"""
import re
from dataclasses import dataclass, field, replace

LEVELS = ("Enemy", "Unfriendly", "Neutral", "Friendly", "Ally")
_HEADER = re.compile(r"^[\s*_#]*(GOALS|RELATIONSHIPS)[\s*_]*:[\s*_]*(.*)$", re.I)
_PAIR = re.compile(r"([A-Za-z][A-Za-z_' -]*?)\s*[=:]\s*([A-Za-z]+)")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Stance:
    goals: list[str] = field(default_factory=list)
    relationships: dict[str, str] = field(default_factory=dict)

    def render(self) -> str:
        if not self.goals and not self.relationships:
            return "Your goals: none set yet."
        lines = ["Your goals:"] + [f"- {g}" for g in self.goals] if self.goals else ["Your goals: none set yet."]
        if self.relationships:
            lines.append("How you regard the others: " + ", ".join(f"{k} {v}" for k, v in sorted(self.relationships.items())))
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {"goals": list(self.goals), "relationships": dict(self.relationships)}


def parse_reflection(text: str, previous: Stance) -> tuple[str, Stance]:
    """Split a reflection into the diary entry and the restated stance."""
    entry, goals, relationships, section = [], None, None, None
    for line in text.splitlines():
        header = _HEADER.match(line)
        if header:
            section = header.group(1).upper()
            rest = header.group(2).strip()
            if section == "GOALS":
                goals = [] if goals is None else goals
                if rest:
                    goals.append(rest)
            else:
                relationships = _pairs(rest, relationships or {})
            continue
        if section == "GOALS":
            bullet = _BULLET.match(line)
            if bullet:
                goals.append(bullet.group(1).strip())
            elif line.strip():
                section = None
                entry.append(line)
        elif section == "RELATIONSHIPS" and line.strip():
            relationships = _pairs(line, relationships or {})
        elif section is None:
            entry.append(line)
    stance = previous
    if goals:
        stance = replace(stance, goals=goals)
    if relationships:
        stance = replace(stance, relationships=previous.relationships | relationships)
    return "\n".join(entry).strip(), stance


def _pairs(text: str, into: dict[str, str]) -> dict[str, str]:
    for name, level in _PAIR.findall(text.replace("*", "")):
        level = level.capitalize()
        if level in LEVELS:
            into[name.strip().upper()] = level
    return into
