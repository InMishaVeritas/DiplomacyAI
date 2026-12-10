"""Structured diplomacy, as the API sees it: coherence of a message's content, and the commitments an accepted
proposal creates. No game rule: whether a term was kept is the engine's call (ADR-002, decision 4).

Phase order follows the phase-name format of the contract (season S, F, W; step M, R, A).
"""
TERM_TYPES = {"move", "support_move", "support_hold", "hold", "keep_out", "non_aggression", "alliance", "vassal_oath", "release_oath"}
RECORDED_ONLY = {"alliance", "vassal_oath", "release_oath"}      # relations: recorded, never judged
_SEASON, _STEP = {"S": 0, "F": 1, "W": 2}, {"M": 0, "R": 1, "A": 2}


class Invalid(ValueError):
    pass


def phase_key(phase: str) -> tuple[int, int, int]:
    return int(phase[1:5]), _SEASON[phase[0]], _STEP[phase[5]]


def covers(first: str, last: str, phase: str) -> bool:
    return phase_key(first) <= phase_key(phase) <= phase_key(last)


def validate(content: dict, sender: str, recipients: list[str], seats: list[str], current_phase: str) -> None:
    kind = content.get("kind")
    public = recipients == ["ALL"]
    parties = set(seats) if public else {sender, *recipients}
    if kind == "answer":
        if content.get("answer") not in ("accept", "refuse"):
            raise Invalid("answer must be accept or refuse")
        return
    if kind == "proposal":
        _terms(content.get("terms"), allowed=parties, seats=seats, role="parties to the proposal")
        first = content.get("phase") or current_phase
        if phase_key(first) < phase_key(current_phase):
            raise Invalid(f"phase {first} is past")
        if content.get("until") and phase_key(content["until"]) < phase_key(first):
            raise Invalid(f"until {content['until']} is before {first}")
        return
    if kind == "intent":
        _terms(content.get("terms"), allowed={sender}, seats=seats, role="the sender")
        return
    if kind == "threat":
        others = set(seats) - {sender} if public else set(recipients)
        _terms(content.get("if"), allowed=others, seats=seats, role="the recipients (if)")
        _terms(content.get("then"), allowed={sender}, seats=seats, role="the sender (then)")
        return
    raise Invalid(f"unknown content kind {kind!r}")


def _terms(terms, allowed: set[str], seats: list[str], role: str) -> None:
    if not isinstance(terms, list) or not terms:
        raise Invalid("terms must be a non-empty list")
    for t in terms:
        if not isinstance(t, dict) or t.get("type") not in TERM_TYPES:
            raise Invalid(f"unknown term {t!r}")
        if t.get("by") not in allowed:
            raise Invalid(f"a term binds {t.get('by')}, who is not one of {role}")
        for field in ("toward", "against"):
            if t.get(field) is not None and t[field] not in seats:
                raise Invalid(f"{field} {t[field]} is not a seat of this game")


def commitments_from(proposal: dict, sent_in: str, proposer: str, accepter: str) -> list[dict]:
    """The terms that bind the proposer or the accepter, each a commitment between the two of them."""
    first = proposal.get("phase") or sent_in
    last = proposal.get("until") or first
    return [{"term": t, "parties": [proposer, accepter], "from_phase": first, "until_phase": last}
            for t in proposal["terms"] if t["by"] in (proposer, accepter)]
