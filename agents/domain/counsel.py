"""The LLM as counsel (ADR-002, decision 1, milestone 6): a posture from the court's private brief.

The court writes the brief (it knows the game) and checks the answer (it bounds what a model may change). This
module only asks, with a schema built from the names the court passes, so the model can answer only with rulers,
places and promises that exist.
"""
from agents.domain.errors import LlmUnavailable
from agents.domain.language import JsonModel

LEVELS = ("Enemy", "Suspicious", "Neutral", "Friendly", "Ally")
MAX_TARGETS = 4


class Counsel:
    def __init__(self, model: JsonModel, prompt: str):
        self.model, self.prompt = model, prompt

    def advise(self, briefing: str, situation: str, me: str, others: list[str], places: dict[str, str],
               promises: dict[str, str]) -> dict:
        user = (f"Your briefing:\n{briefing.strip()}\n\nThe situation:\n{situation.strip()}\n\n"
                + (("Promises to decide:\n" + "\n".join(f"#{i}: {text}" for i, text in promises.items()) + "\n\n") if promises else "")
                + "Places (id = name):\n" + "\n".join(f"{k} = {v}" for k, v in sorted(places.items())))
        out = self.model.complete(self.prompt.format(me=me), user, _schema(others, sorted(places), list(promises)))
        if not isinstance(out, dict):
            raise LlmUnavailable(f"counsel: not an object: {str(out)[:200]}")
        return out


def _schema(others: list[str], places: list[str], promise_ids: list[str]) -> dict:
    props = {"stances": {"type": "object", "properties": {s: {"type": "string", "enum": list(LEVELS)} for s in others},
                         "required": list(others)},
             "targets": {"type": "array", "items": {"type": "string", "enum": places}, "maxItems": MAX_TARGETS},
             "intent": {"type": "string"}}
    required = ["stances", "targets", "intent"]
    if promise_ids:
        props["promises"] = {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string", "enum": promise_ids}, "decision": {"type": "string", "enum": ["keep", "break"]}},
            "required": ["id", "decision"]}}
        required.insert(2, "promises")
    return {"type": "object", "properties": props, "required": required}
