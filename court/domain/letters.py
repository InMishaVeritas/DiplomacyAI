"""Template letters around structured content: the court's voice until the LLM voice exists (ADR-002, milestone 6).
The content is what binds; the letter only says it."""
from court.domain.personality import Personality


def _term(t: dict, me: str) -> str:
    who = "I" if t.get("by") == me else t.get("by", "?").title()
    k = t.get("type")
    if k == "non_aggression":
        return f"{who} will not move against {('you' if t.get('by') == me else 'me') if t.get('toward') else '?'}"
    if k == "keep_out":
        return f"{who} will keep out of {', '.join(t.get('provinces') or [])}"
    if k == "hold":
        return f"{who} will hold in {t.get('unit')}"
    if k == "move":
        return f"{who} will move {t.get('unit') or 'a unit'} to {t.get('target')}"
    if k == "support_hold":
        return f"{who} will support {t.get('target')} where it stands"
    if k == "support_move":
        return f"{who} will support the move into {t.get('target')}"
    if k == "alliance":
        return f"{who} will stand with {(t.get('toward') or '').title()}" + (f" against {t['against'].title()}" if t.get("against") else "")
    return f"{who} swear{'' if who == 'I' else 's'} {k.replace('_', ' ')}"


def letter(content: dict, me: str, to: str, p: Personality) -> str:
    blunt = p.aggression >= 0.6
    greet = f"{to.title()}," if blunt else f"To the court of {to.title()}, greetings."
    kind = content["kind"]
    if kind == "proposal":
        body = "; ".join(_term(t, me) for t in content["terms"])
        ask = "Agreed?" if blunt else "Do you accept these terms?"
        return f"{greet} I propose this, for {content.get('phase', 'this season')}: {body}. {ask}"
    if kind == "answer":
        if content["answer"] == "accept":
            return f"{greet} {'Agreed.' if blunt else 'We accept, and will hold to our word.'}"
        return f"{greet} {'No.' if blunt else 'We must decline, for now.'}"
    if kind == "intent":
        return f"{greet} Know this: " + "; ".join(_term(t, me) for t in content["terms"]) + "."
    if kind == "threat":
        return f"{greet} Should you act so, " + "; ".join(_term(t, me) for t in content["then"]) + "."
    return greet
