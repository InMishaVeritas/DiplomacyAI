"""Posture (ADR-002, decision 1 and milestone 6): the court's judgement of the moment, between its memory and its
decisions. A stance per ruler, this year's target places, and which open promises it means to keep.

By rules, the posture is empty: stances come from the ledger, targets from the character, and every promise weighs
as the character says. That is the court of milestone 3, unchanged. A model may give a posture (the counsel); the
court checks it here and bounds it, so memory still counts: a stance moves at most two levels from what the facts
say, and a promise the court does not hold cannot be broken.
"""
from dataclasses import dataclass, field, replace

from court.domain.ledger import Ledger
from court.domain.letters import _term
from court.domain.personality import Personality

LEVELS = ("Enemy", "Suspicious", "Neutral", "Friendly", "Ally")
MAX_SHIFT = 2
MAX_TARGETS = 4
TARGET_WEIGHT = 2.0
MAX_INTENT = 300


@dataclass(frozen=True)
class Posture:
    stances: dict[str, str] = field(default_factory=dict)       # seat -> level; absent: the ledger's
    targets: tuple[str, ...] = ()                                 # places sought this year, on top of the character's
    promises: dict[str, str] = field(default_factory=dict)      # commitment id -> keep | break; absent: keep
    intent: str = ""
    source: str = "rules"


class Judgement:
    """What diplomacy and strategy consult: the ledger's facts, seen through the posture."""

    def __init__(self, ledger: Ledger, posture: Posture):
        self.ledger, self.posture = ledger, posture

    def stance(self, other: str) -> str:
        return self.posture.stances.get(other) or self.ledger.stance(other)

    def score(self, other: str) -> float:
        return self.ledger.score(other)


def personality_with(p: Personality, posture: Posture) -> Personality:
    if not posture.targets:
        return p
    targets = dict(p.targets)
    for t in posture.targets:
        targets[t] = targets.get(t, 0.0) + TARGET_WEIGHT
    return replace(p, targets=targets)


def kept(commitments: list[dict], posture: Posture) -> list[dict]:
    """The terms that still bind the orders: every commitment but those the posture means to break."""
    return [c["term"] for c in commitments if posture.promises.get(str(c["id"])) != "break"]


def from_counsel(raw: dict, ledger: Ledger, me: str, seats: list[str], places: dict[str, str], promise_ids: set[str],
                 held: set[str] = frozenset()) -> Posture:
    """A model's posture, as far as the court can hold it."""
    raw = raw if isinstance(raw, dict) else {}
    stances = {}
    for seat, level in (raw.get("stances") if isinstance(raw.get("stances"), dict) else {}).items():
        if seat in seats and seat != me and level in LEVELS:
            now = LEVELS.index(ledger.stance(seat))
            stances[seat] = LEVELS[max(now - MAX_SHIFT, min(now + MAX_SHIFT, LEVELS.index(level)))]
    targets = []
    for t in raw.get("targets") if isinstance(raw.get("targets"), list) else []:
        if t in places and t not in held and t not in targets and len(targets) < MAX_TARGETS:
            targets.append(t)
    promises = {}
    for d in raw.get("promises") if isinstance(raw.get("promises"), list) else []:
        if isinstance(d, dict) and str(d.get("id")) in promise_ids and d.get("decision") in ("keep", "break"):
            promises[str(d["id"])] = d["decision"]
    intent = raw.get("intent") if isinstance(raw.get("intent"), str) else ""
    return Posture(stances=stances, targets=tuple(targets), promises=promises, intent=intent.strip()[:MAX_INTENT], source="model")


def needs_posture(phase: str, last: str | None, alarms: set[str]) -> bool:
    """At the start, each winter, and when something alarming happened; never twice in one season."""
    if last == phase:
        return False
    return last is None or phase.startswith("W") or bool(alarms)


def season(phase: str) -> str:
    name = {"S": "Spring", "F": "Autumn", "W": "Winter"}.get(phase[:1], phase)
    step = {"M": "", "R": " (retreats)", "A": " (builds)"}.get(phase[5:6], "")
    return f"{name} {phase[1:5]}{step}"


def situation_text(me: str, phase: str, board: dict, ledger: Ledger, facts: list[str], commitments: list[dict],
                   offers: list[dict], last_intent: str, places: dict[str, str]) -> str:
    """The private brief the counsel reads: board, trust from deeds, recent facts, open promises, offers waiting."""
    mine = board.get(me, {})
    counts = ", ".join(f"{s} {len(b.get('centres', []))}" for s, b in sorted(board.items(), key=lambda x: -len(x[1].get("centres", []))))
    others = sorted((set(board) | set(ledger.scores)) - {me})
    lines = [f"It is {season(phase)}. You rule {me}.",
             f"Centres held: {counts}.",
             f"Your units: {', '.join(mine.get('units', [])) or 'none'}. Your centres: {', '.join(mine.get('centres', [])) or 'none'}.",
             "How the others have treated you (from deeds only): " + ", ".join(f"{s}: {ledger.stance(s)}" for s in others) + "."]
    if facts:
        lines += ["Recent facts:"] + [f"- {f}" for f in facts]
    if commitments:
        lines.append("Your open promises (decide keep or break for each):")
        for c in commitments:
            named = sorted({p[:3] for p in [c["term"].get("unit"), c["term"].get("target"), *(c["term"].get("provinces") or [])] if p})
            where = f" [{', '.join(f'{p} = {places[p]}' for p in named if p in places)}]" if named else ""
            other = next((p for p in c.get("parties", []) if p != me), "?")
            lines.append(f"- #{c['id']}: {_term(c['term'], me)}, to {other}, until {season(c.get('until_phase', phase))}{where}")
    if offers:
        lines.append("Offers waiting for your answer:")
        for o in offers:
            lines.append(f"- from {o['sender']}: " + "; ".join(_term(t, me) for t in o["content"].get("terms", [])))
    if last_intent:
        lines.append(f"Your last intent: {last_intent}")
    return "\n".join(lines)
