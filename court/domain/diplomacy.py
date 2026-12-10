"""The court's diplomacy as rules: whom to offer peace, which proposals to accept. Structured content only;
the letters around it are written elsewhere (templates now, the LLM voice later)."""
from dataclasses import replace

from court.domain.ledger import Ledger
from court.domain.personality import Personality
from court.domain.strategy import Obligations, Situation, choose_orders, obligations_from

HOSTILE = {"Suspicious", "Enemy"}
ORDER_TERMS = {"move", "support_move", "support_hold", "hold"}
RELATIONS = {"alliance", "vassal_oath", "release_oath"}
REACH = 2                                                    # steps that make two courts neighbours


def _planned_dests(sit: Situation, p: Personality, ledger: Ledger) -> set[str]:
    return {o.split(" - ")[1][:3] for o in choose_orders(sit, replace(p, word=1.0), ledger) if " - " in o and " S " not in o}


def _their_places(sit: Situation, seat: str) -> set[str]:
    s = sit.board.get(seat, {})
    return {u[2:5] for u in s.get("units", [])} | {c[:3] for c in s.get("centres", [])}


def neighbours(sit: Situation) -> list[str]:
    mine = sit.board.get(sit.me, {}).get("units", [])
    out = []
    for seat, s in sit.board.items():
        if seat == sit.me:
            continue
        if any((d := sit.geo.distance(u, p)) is not None and d <= REACH for u in mine for p in _their_places(sit, seat)):
            out.append(seat)
    return sorted(out)


def _honest(p: Personality) -> bool:
    return p.word >= 0.5


def proposals(sit: Situation, p: Personality, ledger: Ledger, committed_with: set[str]) -> list[dict]:
    """Mutual non-aggression for this phase, offered to neighbours not hostile, not already bound, not about to be attacked."""
    plan = _planned_dests(sit, p, ledger)
    out = []
    for seat in neighbours(sit):
        if seat in committed_with or ledger.stance(seat) in HOSTILE:
            continue
        if _honest(p) and plan & _their_places(sit, seat):
            continue
        out.append({"to": seat, "content": {"kind": "proposal", "phase": sit.phase, "terms": [
            {"by": sit.me, "type": "non_aggression", "toward": seat}, {"by": seat, "type": "non_aggression", "toward": sit.me}]}})
    return out


def answer(proposal: dict, sit: Situation, p: Personality, ledger: Ledger) -> dict:
    sender, terms = proposal["sender"], proposal["content"]["terms"]
    mine = [t for t in terms if t.get("by") == sit.me]
    stance = ledger.stance(sender)
    accept = stance not in HOSTILE
    if any(t["type"] in RELATIONS for t in mine):
        accept = accept and stance == "Ally"
    if any(t["type"] in ORDER_TERMS for t in mine):
        accept = accept and stance in ("Ally", "Friendly")
    if accept and _honest(p) and proposal.get("phase", sit.phase) == sit.phase:
        accept = not (_planned_dests(sit, p, ledger) & obligations_from(mine, sit).forbidden)
    return {"to": sender, "reply_to": proposal["id"], "content": {"kind": "answer", "answer": "accept" if accept else "refuse"}}


# --- free text (ADR-002, milestone 5) --------------------------------------------------------------------------------

def consider_letter(read: dict | None, letter: dict, sit: Situation, p: Personality, ledger: Ledger) -> dict:
    """A letter without content, as the ear read it → the court's reply ("say": restate, refuse or acknowledge).

    Free text binds no one: the API makes commitments only from structured proposals. So agreeing means restating
    the terms as the court's own proposal, which the writer seals with Accept. A misreading is seen before it binds."""
    sender = letter["sender"]
    terms = well_formed((read or {}).get("terms") or [], sender, sit)
    out = {"to": sender, "reply_to": letter["id"]}
    if not terms:
        return out | {"content": None, "say": "acknowledge"}
    content = {"kind": "proposal", "phase": sit.phase, "terms": terms}
    decided = answer({"id": letter["id"], "sender": sender, "phase": sit.phase, "content": content}, sit, p, ledger)
    if decided["content"]["answer"] == "accept":
        return out | {"content": content, "say": "restate"}
    return out | {"content": None, "say": "refuse"}


_NEEDS = {"move": ("target",), "support_move": ("target", "supported"), "support_hold": ("target",)}
_PARTNERED = {"non_aggression", "alliance", "vassal_oath", "release_oath"}


def well_formed(terms: list, sender: str, sit: Situation) -> list[dict]:
    """The terms a two-party deal between `sender` and this court can hold, on this map; the rest dropped."""
    seats, places = set(sit.power_of) | set(sit.board), sit.geo.provinces
    out = []
    for t in terms:
        if not isinstance(t, dict) or t.get("by") not in (sender, sit.me):
            continue
        other = sit.me if t["by"] == sender else sender
        t = dict(t)
        if any(t.get(f) is not None and t[f][:3] not in places for f in ("unit", "target", "supported")):
            continue
        if any(not t.get(f) for f in _NEEDS.get(t.get("type"), ())):
            continue
        if t.get("type") == "keep_out":
            t["provinces"] = [x for x in t.get("provinces") or [] if x[:3] in places]
            if not t["provinces"]:
                continue
        if t.get("type") in _PARTNERED and t.get("toward") not in seats:
            t["toward"] = other                            # no partner named: the deal's other party
        if t.get("type") == "non_aggression" and t["toward"] != other:
            continue                                       # peace with a third seat is not this deal: drop, never redirect
        if t.get("against") is not None and t["against"] not in seats:
            del t["against"]
        if t not in out:
            out.append(t)
    return out
