"""ADR-002 milestone 5: the LLM as voice (gist → letter in character) and ear (free text → proposal terms).

The model is a port that answers with JSON following a schema. These tests use a scripted model: what is checked
is what the domain asks for and what it accepts back, never the model's skill."""
import pytest

from agents.domain.errors import LlmUnavailable
from agents.domain.language import Ear, Voice

SEATS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]
PLACES = {"TRI": "Trieste", "VEN": "Venice", "TYR": "Tyrolia", "PIE": "Piedmont", "ION": "Ionian Sea"}


class ScriptedModel:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def complete(self, system: str, user: str, schema: dict) -> dict:
        self.calls.append({"system": system, "user": user, "schema": schema})
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


# --- voice ---------------------------------------------------------------------------------------------------------

def voice(model):
    return Voice(model, prompt="Write as {me} to {to}.")


def test_the_voice_is_given_persona_recipient_standing_and_gist():
    model = ScriptedModel({"letter": "  Brother of Vienna, let us keep the peace.  "})
    text = voice(model).write(persona="You want the sea.", me="ITALY", to="AUSTRIA", standing="Friendly",
                              gist="I propose: I will keep out of TRI. Do you accept?")
    assert text == "Brother of Vienna, let us keep the peace."
    call = model.calls[0]
    assert "ITALY" in call["system"] and "AUSTRIA" in call["system"]
    for part in ("You want the sea.", "Friendly", "I will keep out of TRI"):
        assert part in call["user"]
    assert call["schema"]["required"] == ["letter"]


def test_an_empty_or_unshaped_letter_is_a_failure_so_the_court_falls_back_to_its_template():
    for bad in ({"letter": "   "}, {"text": "hello"}, {"letter": 3}):
        with pytest.raises(LlmUnavailable):
            voice(ScriptedModel(bad)).write("", "ITALY", "AUSTRIA", "Neutral", "Agreed.")


def test_placeholders_and_closing_lines_are_removed():
    raw = "Your Majesty,\n\nWe propose peace for spring 1901. Do you agree?\n\nWith warm regards,\n[Your Majesty's Name]"
    assert voice(ScriptedModel({"letter": raw})).write("", "ITALY", "AUSTRIA", "Neutral", "g") == \
        "Your Majesty,\n\nWe propose peace for spring 1901. Do you agree?"
    with pytest.raises(LlmUnavailable):                     # nothing left but a placeholder
        voice(ScriptedModel({"letter": "[Your Name]"})).write("", "ITALY", "AUSTRIA", "Neutral", "g")


def test_an_overlong_letter_is_cut_at_a_sentence():
    long = "We agree. " * 300
    text = voice(ScriptedModel({"letter": long})).write("", "ITALY", "AUSTRIA", "Neutral", "Agreed.")
    assert len(text) <= Voice.MAX_CHARS and text.endswith(".")


# --- ear -----------------------------------------------------------------------------------------------------------

def ear(model):
    return Ear(model, prompt="You read letters.")


def read(model, text="Keep your armies out of Trieste and I will not attack you."):
    return ear(model).read(text, sender="AUSTRIA", me="ITALY", seats=SEATS, places=PLACES, phase="S1901M")


def term(**t):
    base = {"by": "", "type": "", "unit": "", "target": "", "supported": "", "provinces": [], "toward": "", "against": ""}
    return base | t


def test_the_schema_limits_names_to_the_two_writers_the_seats_and_the_known_places():
    model = ScriptedModel({"kind": "none", "terms": []})
    read(model)
    schema = model.calls[0]["schema"]
    t = schema["properties"]["terms"]["items"]["properties"]
    assert set(t["by"]["enum"]) == {"AUSTRIA", "ITALY"}
    assert set(t["toward"]["enum"]) == set(SEATS) | {""}
    assert set(t["target"]["enum"]) == set(PLACES) | {""}
    assert set(t["provinces"]["items"]["enum"]) == set(PLACES)
    assert set(schema["properties"]["kind"]["enum"]) == {"proposal", "none"}


def test_the_letter_its_writer_and_the_places_with_their_names_are_in_the_prompt():
    model = ScriptedModel({"kind": "none", "terms": []})
    read(model, text="Stay out of Trieste.")
    user = model.calls[0]["user"]
    assert "Stay out of Trieste." in user and "AUSTRIA" in user and "TRI = Trieste" in user


def test_a_proposal_comes_back_with_empty_fields_dropped():
    model = ScriptedModel({"kind": "proposal", "terms": [
        term(by="ITALY", type="keep_out", provinces=["TRI"]), term(by="AUSTRIA", type="non_aggression", toward="ITALY")]})
    assert read(model) == {"kind": "proposal", "phase": "S1901M", "terms": [
        {"by": "ITALY", "type": "keep_out", "provinces": ["TRI"]},
        {"by": "AUSTRIA", "type": "non_aggression", "toward": "ITALY"}]}


def test_nothing_to_bind_reads_as_none():
    assert read(ScriptedModel({"kind": "none", "terms": []})) is None
    assert read(ScriptedModel({"kind": "proposal", "terms": []})) is None


def test_an_answer_outside_the_schema_is_dropped_term_by_term():
    model = ScriptedModel({"kind": "proposal", "terms": [
        term(by="FRANCE", type="hold"),                         # neither writer
        term(by="ITALY", type="bribe"),                         # not a term of the contract
        term(by="ITALY", type="keep_out", provinces=["XXX"]),   # unknown place: nothing left to keep out of
        "nonsense",
        term(by="AUSTRIA", type="move", unit="TRI", target="VEN")]})
    assert read(model)["terms"] == [{"by": "AUSTRIA", "type": "move", "unit": "TRI", "target": "VEN"}]


def test_a_term_keeps_only_the_fields_its_type_uses():
    model = ScriptedModel({"kind": "proposal", "terms": [
        term(by="AUSTRIA", type="non_aggression", toward="ITALY", target="TRI", provinces=["VEN"]),
        term(by="ITALY", type="keep_out", provinces=["TRI"], toward="AUSTRIA", target="TRI"),
        term(by="AUSTRIA", type="support_move", unit="TRI", supported="TYR", target="VEN", toward="ITALY")]})
    assert read(model)["terms"] == [
        {"by": "AUSTRIA", "type": "non_aggression", "toward": "ITALY"},
        {"by": "ITALY", "type": "keep_out", "provinces": ["TRI"]},
        {"by": "AUSTRIA", "type": "support_move", "unit": "TRI", "target": "VEN", "supported": "TYR"}]


def test_a_model_failure_is_passed_on():
    with pytest.raises(LlmUnavailable):
        read(ScriptedModel(LlmUnavailable("down")))
    with pytest.raises(LlmUnavailable):
        read(ScriptedModel(["not", "an", "object"]))
