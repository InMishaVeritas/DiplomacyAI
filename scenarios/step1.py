"""The Step 1 scenario as a game-creation request: personas and oaths as seat briefings, secret ambitions as
conditions the engine grades. Texts come from step1/scenario.py; the conditions encode the grading of
step1/ambitions.py (tests/scenarios check that both agree).

This is game design content, sent through the API by the admin. The agent layer never reads it.
"""
from step1 import scenario as s1

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]


def _hold(*p):
    return {"type": "hold_all", "provinces": list(p)}


def _vs(other, op):
    return {"type": "centres_vs", "other": other, "op": op}


HOMES_RUSSIA = ["MOS", "STP", "WAR", "SEV"]
BALKANS = ["SER", "GRE", "RUM", "BUL"]
CONDITIONS = {
    "AUSTRIA": ({"type": "all_of", "conditions": [_hold("VIE", "BUD", "TRI"), {"type": "hold_at_least", "provinces": BALKANS, "n": 3}]},
                {"type": "all_of", "conditions": [_hold("VIE", "BUD", "TRI"), {"type": "hold_at_least", "provinces": BALKANS, "n": 2}]}),
    "ITALY": ({"type": "all_of", "conditions": [_hold("ROM", "NAP", "VEN", "TUN"), _vs("AUSTRIA", ">=")]},
              _hold("ROM", "NAP", "VEN", "TUN")),
    "FRANCE": ({"type": "centres_at_least", "n": 9}, {"type": "centres_at_least", "n": 7}),
    "ENGLAND": ({"type": "all_of", "conditions": [{"type": "max_centres_any", "n": 7}, {"type": "centres_at_least", "n": 5}]},
                {"type": "max_centres_any", "n": 8}),
    "GERMANY": (_hold("HOL", "BEL", "DEN"), {"type": "hold_at_least", "provinces": ["HOL", "BEL", "DEN"], "n": 2}),
    "RUSSIA": ({"type": "held_every_winter", "provinces": HOMES_RUSSIA}, _hold(*HOMES_RUSSIA)),
    "TURKEY": ({"type": "all_of", "conditions": [_hold("SEV"), _vs("RUSSIA", ">")]},
               {"type": "any_of", "conditions": [_hold("SEV"), _vs("RUSSIA", ">")]}),
}


def ambition(power: str, end_year: int) -> dict:
    kind, text = s1.AMBITIONS[power]
    full, partial = CONDITIONS[power]
    return {"kind": kind, "text": text.format(y=end_year), "full": full, "partial": partial}


def game_body(end_year: int = s1.END_YEAR, negotiation_rounds: int = 2, label: str = "step1", deadlines: dict | None = None) -> dict:
    seats = [{"seat": p, "power": p, "briefing": s1.system_prompt(p).replace(str(s1.END_YEAR), str(end_year)),
              "ambition": ambition(p, end_year)} for p in POWERS]
    rules = {"max_year": end_year, "negotiation_rounds": negotiation_rounds}
    if deadlines:
        rules["deadlines"] = deadlines
    return {"map": "standard", "label": label, "public_briefing": s1.PUBLIC_OATH, "seats": seats, "rules": rules}
