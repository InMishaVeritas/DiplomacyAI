"""The LLM as voice and ear (ADR-002, decision 1): language only, nothing else.

- Voice: a gist the court has already decided (what the letter must say) → a letter in the writer's character.
- Ear: a free-text letter → the proposal it makes, as contract terms, or None.

Neither decides anything. The court chooses what to say and whether to agree; the API checks that content is
coherent; the engine judges whether a term was kept. The ear's schema is built from the names the caller passes
(the two writers, the seats, the places), so the model can only answer with names that exist in this game.
"""
from typing import Protocol

from agents.domain.errors import LlmUnavailable

TERM_TYPES = ("move", "support_move", "support_hold", "hold", "keep_out", "non_aggression", "alliance", "vassal_oath",
              "release_oath")                                    # the contract's Term.type vocabulary
_PLACE_FIELDS = ("unit", "target", "supported")
_SEAT_FIELDS = ("toward", "against")
FIELDS = {"move": ("unit", "target"), "hold": ("unit",), "support_hold": ("unit", "target"),
          "support_move": ("unit", "target", "supported"), "keep_out": ("provinces",), "non_aggression": ("toward",),
          "alliance": ("toward", "against"), "vassal_oath": ("toward",), "release_oath": ("toward",)}   # as the contract's Term


class JsonModel(Protocol):
    """A model that answers one system + user prompt with a JSON object following `schema` (enforced by the server)."""

    def complete(self, system: str, user: str, schema: dict) -> dict: ...


class Voice:
    MAX_CHARS = 900
    SCHEMA = {"type": "object", "properties": {"letter": {"type": "string"}}, "required": ["letter"]}

    def __init__(self, model: JsonModel, prompt: str):
        self.model, self.prompt = model, prompt

    def write(self, persona: str, me: str, to: str, standing: str, gist: str) -> str:
        user = (f"Your character:\n{persona.strip() or '(none given)'}\n\n"
                f"How you regard {to}: {standing}\n\n"
                f"What the letter must say, no more and no less:\n{gist}")
        out = self.model.complete(self.prompt.format(me=me, to=to), user, self.SCHEMA)
        text = out.get("letter") if isinstance(out, dict) else None
        text = _tidy(text) if isinstance(text, str) else ""
        if not text:
            raise LlmUnavailable(f"voice: no letter in {str(out)[:200]}")
        return _cut(text, self.MAX_CHARS)


class Ear:
    def __init__(self, model: JsonModel, prompt: str):
        self.model, self.prompt = model, prompt

    def read(self, text: str, sender: str, me: str, seats: list[str], places: dict[str, str], phase: str) -> dict | None:
        """The proposal `sender` makes to `me` in `text`, for `phase`; None when the letter binds no one."""
        writers = [sender, me]
        user = (f"The letter, from {sender} to {me}:\n<<<\n{text}\n>>>\n\n"
                f"{sender} is the writer; {me} is the reader. Seats: {', '.join(seats)}.\n"
                f"Places (id = name):\n" + "\n".join(f"{k} = {v}" for k, v in sorted(places.items())))
        out = self.model.complete(self.prompt.format(sender=sender, me=me), user, _ear_schema(writers, seats, sorted(places)))
        if not isinstance(out, dict):
            raise LlmUnavailable(f"ear: not an object: {str(out)[:200]}")
        if out.get("kind") != "proposal":
            return None
        terms = [t for t in (_clean(t, writers, seats, places) for t in out.get("terms") or []) if t]
        return {"kind": "proposal", "phase": phase, "terms": terms} if terms else None


def _ear_schema(writers: list[str], seats: list[str], places: list[str]) -> dict:
    place = {"type": "string", "enum": places + [""]}
    seat = {"type": "string", "enum": seats + [""]}
    term = {"type": "object",
            "properties": {"by": {"type": "string", "enum": writers}, "type": {"type": "string", "enum": list(TERM_TYPES)},
                           "unit": place, "target": place, "supported": place,
                           "provinces": {"type": "array", "items": {"type": "string", "enum": places}},
                           "toward": seat, "against": seat},
            "required": ["by", "type", "unit", "target", "supported", "provinces", "toward", "against"]}
    return {"type": "object",
            "properties": {"kind": {"type": "string", "enum": ["proposal", "none"]}, "terms": {"type": "array", "items": term}},
            "required": ["kind", "terms"]}


def _clean(t, writers: list[str], seats: list[str], places: dict[str, str]) -> dict | None:
    """One term as the contract writes it, or None when it falls outside the schema (servers do not all enforce it)."""
    if not isinstance(t, dict) or t.get("by") not in writers or t.get("type") not in TERM_TYPES:
        return None
    out = {"by": t["by"], "type": t["type"]}
    used = FIELDS[t["type"]]
    for f in _PLACE_FIELDS:
        if f in used and t.get(f) in places:
            out[f] = t[f]
    for f in _SEAT_FIELDS:
        if f in used and t.get(f) in seats:
            out[f] = t[f]
    if t["type"] == "keep_out":
        kept = [p for p in t.get("provinces") or [] if p in places]
        if not kept:
            return None
        out["provinces"] = kept
    return out


_CLOSINGS = ("with warm regards", "warm regards", "regards", "sincerely", "yours", "respectfully", "with respect")


def _tidy(text: str) -> str:
    """Drop placeholder lines ("[Your Name]") and a bare closing line at the end: the letter is signed by its seat."""
    lines = [ln for ln in text.strip().splitlines() if not (ln.strip().startswith("[") and ln.strip().endswith("]"))]
    while lines and (not lines[-1].strip() or lines[-1].strip().rstrip(",.").lower() in _CLOSINGS):
        lines.pop()
    return "\n".join(lines).strip()


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[:limit]
    end = max(head.rfind(". "), head.rfind("! "), head.rfind("? "))
    return head[: end + 1] if end > 0 else head.rstrip() + "…"
