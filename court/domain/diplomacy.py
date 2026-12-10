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
