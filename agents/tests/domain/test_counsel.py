"""ADR-002 milestone 6: the counsel. A model reads the court's private brief and answers with a posture: a stance per
ruler, a few target places, keep or break for each open promise, one line of intent. Language only: the court
checks and bounds the answer."""
import pytest

from agents.domain.counsel import LEVELS, Counsel
from agents.domain.errors import LlmUnavailable
from agents.tests.domain.test_language import ScriptedModel

OTHERS = ["AUSTRIA", "FRANCE", "TURKEY"]
PLACES = {"TRI": "Trieste", "TUN": "Tunis"}
PROMISES = {"7": "I will keep out of TRI, to AUSTRIA"}
ANSWER = {"stances": {"AUSTRIA": "Suspicious", "FRANCE": "Neutral", "TURKEY": "Ally"}, "targets": ["TRI"],
          "promises": [{"id": "7", "decision": "break"}], "intent": "Turn on Vienna with the Sultan."}


def advise(model, promises=PROMISES):
    return Counsel(model, prompt="You counsel the ruler of {me}.").advise(
        briefing="# Your secret ambition: Liberty", situation="It is Winter 1901.", me="ITALY", others=OTHERS,
        places=PLACES, promises=promises)


def test_the_counsel_reads_the_briefing_and_the_situation():
    model = ScriptedModel(ANSWER)
    assert advise(model) == ANSWER
    call = model.calls[0]
    assert "ITALY" in call["system"]
    for part in ("Liberty", "Winter 1901", "TRI = Trieste", "#7: I will keep out of TRI"):
        assert part in call["user"], part


def test_the_schema_names_every_other_ruler_the_known_places_and_the_open_promises():
    model = ScriptedModel(ANSWER)
    advise(model)
    s = model.calls[0]["schema"]["properties"]
    assert s["stances"]["required"] == OTHERS and s["stances"]["properties"]["TURKEY"]["enum"] == list(LEVELS)
    assert s["targets"]["items"]["enum"] == ["TRI", "TUN"] and s["targets"]["maxItems"] == 4
    assert s["promises"]["items"]["properties"]["id"]["enum"] == ["7"]
    assert s["promises"]["items"]["properties"]["decision"]["enum"] == ["keep", "break"]


def test_without_open_promises_there_is_nothing_to_decide():
    model = ScriptedModel({k: v for k, v in ANSWER.items() if k != "promises"})
    advise(model, promises={})
    schema = model.calls[0]["schema"]
    assert "promises" not in schema["properties"] and "promises" not in schema["required"]


def test_a_failure_or_an_unshaped_answer_is_passed_on():
    with pytest.raises(LlmUnavailable):
        advise(ScriptedModel(LlmUnavailable("down")))
    with pytest.raises(LlmUnavailable):
        advise(ScriptedModel(["not", "a", "posture"]))
