"""The structured diplomacy part of the contract (ADR-002, decision 3), checked on examples."""
import pytest
from jsonschema import Draft202012Validator

from tests.integration.contract import _REGISTRY, _URI


def valid(schema: str, value) -> bool:
    v = Draft202012Validator({"$ref": f"{_URI}#/components/schemas/{schema}"}, registry=_REGISTRY)
    return v.is_valid(value)


PROPOSAL = {"kind": "proposal", "phase": "S1901M", "terms": [
    {"by": "ITALY", "type": "keep_out", "provinces": ["TYR", "TRI"]},
    {"by": "AUSTRIA", "type": "support_move", "unit": "ALB", "supported": "ION", "target": "GRE"}]}


@pytest.mark.parametrize("content", [
    PROPOSAL,
    {"kind": "proposal", "terms": [{"by": "ITALY", "type": "alliance", "toward": "AUSTRIA", "against": "TURKEY"}], "until": "W1903A"},
    {"kind": "answer", "answer": "accept"},
    {"kind": "threat", "if": [{"by": "AUSTRIA", "type": "move", "target": "VEN"}], "then": [{"by": "ITALY", "type": "move", "unit": "VEN", "target": "TRI"}]},
    {"kind": "intent", "terms": [{"by": "ITALY", "type": "hold", "unit": "VEN"}]},
])
def test_good_content(content):
    assert valid("MessageContent", content)


@pytest.mark.parametrize("content", [
    {"terms": PROPOSAL["terms"]},                                            # no kind
    {"kind": "proposal", "terms": []},                                       # nothing offered
    {"kind": "proposal", "terms": [{"by": "ITALY", "type": "bribe"}]},       # unknown term
    {"kind": "answer", "answer": "maybe"},
    {"kind": "proposal", "terms": [{"by": "ITALY", "type": "keep_out", "provinces": ["Tyrolia"]}]},
])
def test_bad_content(content):
    assert not valid("MessageContent", content)


def test_a_message_needs_text_or_content():
    assert valid("MessageCreate", {"to": "AUSTRIA", "text": "Greetings."})
    assert valid("MessageCreate", {"to": "AUSTRIA", "content": PROPOSAL})
    assert not valid("MessageCreate", {"to": "AUSTRIA"})


def test_a_commitment_and_its_verdicts():
    c = {"id": "c1", "proposal": "7", "accepted_by": "AUSTRIA", "parties": ["ITALY", "AUSTRIA"],
         "term": PROPOSAL["terms"][0], "from_phase": "S1901M", "until_phase": "S1901M",
         "verdicts": [{"phase": "S1901M", "verdict": "kept"}]}
    assert valid("Commitment", c)
    assert not valid("Commitment", c | {"verdicts": [{"phase": "S1901M", "verdict": "botched"}]})
