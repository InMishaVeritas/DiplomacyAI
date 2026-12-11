"""Template letters around structured content: the court's voice until the LLM voice exists (ADR-002, milestone 6).
The content is what binds; the letter only says it."""
from court.domain.calendar import season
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
        return f"{greet} I propose this, for {season(content.get('phase', 'this season'))}: {body}. {ask}"
    if kind == "answer":
        if content["answer"] == "accept":
            return f"{greet} {'Agreed.' if blunt else 'We accept, and will hold to our word.'}"
        return f"{greet} {'No.' if blunt else 'We must decline, for now.'}"
    if kind == "intent":
        return f"{greet} Know this: " + "; ".join(_term(t, me) for t in content["terms"]) + "."
    if kind == "threat":
        return f"{greet} Should you act so, " + "; ".join(_term(t, me) for t in content["then"]) + "."
    return greet


def reply(say: str, content: dict | None, me: str, to: str, p: Personality) -> str:
    """The court's answer to a free-text letter (milestone 5): the terms it restates for sealing, a refusal, or a nod."""
    blunt = p.aggression >= 0.6
    greet = f"{to.title()}," if blunt else f"To the court of {to.title()}, greetings."
    if say == "restate":
        body = "; ".join(_term(t, me) for t in content["terms"])
        return (f"{greet} If I read you rightly, you propose, for {season(content.get('phase', 'this season'))}: {body}. "
                f"{'So be it: seal it.' if blunt else 'We agree: seal these terms and they bind us both.'}")
    if say == "refuse":
        return f"{greet} {'No. We decline.' if blunt else 'We have read your proposal, and must decline it.'}"
    return f"{greet} {'Noted.' if blunt else ''} We have read your letter.".replace("  ", " ")


def for_voice(gist: str, content: dict | None, places: dict[str, str]) -> str:
    """The gist with the names of the places its terms use, so the voice can name them in full."""
    terms = (content or {}).get("terms", []) + (content or {}).get("if", []) + (content or {}).get("then", [])
    ids = {x[:3] for t in terms for x in [t.get("unit"), t.get("target"), t.get("supported"), *(t.get("provinces") or [])] if x}
    named = [f"{i} = {places[i]}" for i in sorted(ids) if i in places]
    if (content or {}).get("kind") == "answer":                # a bare "No." leaves a model room to invent
        verb = "accepts" if content["answer"] == "accept" else "refuses"
        gist += f"\nThis letter {verb} the proposal they sent, and offers nothing new."
    return gist + ("\nPlaces named: " + ", ".join(named) if named else "")


_PERSONA_SECTIONS =("your character", "the interests of your state", "oaths in force")


def persona(briefing: str) -> str:
    """What the voice may know of its ruler: character, the state's interests, the oaths in force. Never the secret
    ambition, the scoring or the rules (sections are the briefing's `# ` headings)."""
    keep, out = False, []
    for line in briefing.splitlines():
        if line.startswith("# "):
            heading = line[2:].strip().lower()
            keep = heading.startswith(_PERSONA_SECTIONS) and "secret" not in heading
        if keep:
            out.append(line)
    return "\n".join(out).strip()
