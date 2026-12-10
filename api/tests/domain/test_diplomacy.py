"""Structured diplomacy in the API: which messages make sense, and what an accepted proposal binds."""
import pytest

from api.domain.diplomacy import Invalid, commitments_from, covers, phase_key, validate

SEATS = ["ITALY", "AUSTRIA", "FRANCE"]
KEEP_OUT = {"by": "ITALY", "type": "keep_out", "provinces": ["TYR"]}
SUPPORT = {"by": "AUSTRIA", "type": "support_hold", "target": "VEN"}


def test_phases_order_by_year_season_then_step():
    names = ["W1901A", "S1902M", "F1901R", "S1901M", "F1901M", "S1901R"]
    assert sorted(names, key=phase_key) == ["S1901M", "S1901R", "F1901M", "F1901R", "W1901A", "S1902M"]
    assert covers("S1901M", "W1901A", "F1901M") and not covers("S1901M", "S1901M", "F1901M")


def test_a_proposal_binds_only_its_parties():
    validate({"kind": "proposal", "terms": [KEEP_OUT, SUPPORT]}, "ITALY", ["AUSTRIA"], SEATS, "S1901M")
    with pytest.raises(Invalid, match="FRANCE"):
        validate({"kind": "proposal", "terms": [{"by": "FRANCE", "type": "hold", "unit": "PAR"}]}, "ITALY", ["AUSTRIA"], SEATS, "S1901M")


def test_a_public_proposal_may_bind_any_seat():
    validate({"kind": "proposal", "terms": [{"by": "FRANCE", "type": "non_aggression", "toward": "ITALY"}]}, "ITALY", ["ALL"], SEATS, "S1901M")


@pytest.mark.parametrize("content, why", [
    ({"kind": "proposal", "terms": [KEEP_OUT], "phase": "F1900M"}, "past"),
    ({"kind": "proposal", "terms": [KEEP_OUT], "phase": "F1901M", "until": "S1901M"}, "before"),
    ({"kind": "proposal", "terms": [{"by": "ITALY", "type": "non_aggression", "toward": "ROME"}]}, "ROME"),
    ({"kind": "intent", "terms": [SUPPORT]}, "sender"),
    ({"kind": "threat", "if": [KEEP_OUT], "then": [SUPPORT]}, "if"),
])
def test_incoherent_content_is_refused(content, why):
    with pytest.raises(Invalid, match=why):
        validate(content, "ITALY", ["AUSTRIA"], SEATS, "S1901M")


def test_a_threat_names_what_the_recipient_does_and_what_the_sender_will_do():
    validate({"kind": "threat", "if": [{"by": "AUSTRIA", "type": "move", "target": "VEN"}],
              "then": [{"by": "ITALY", "type": "move", "unit": "VEN", "target": "TRI"}]}, "ITALY", ["AUSTRIA"], SEATS, "S1901M")


def test_accepting_makes_one_commitment_per_term_between_the_two_parties():
    proposal = {"kind": "proposal", "terms": [KEEP_OUT, SUPPORT, {"by": "FRANCE", "type": "hold", "unit": "PAR"}], "until": "F1901M"}
    made = commitments_from(proposal, sent_in="S1901M", proposer="ITALY", accepter="AUSTRIA")
    assert [(c["term"]["by"], c["parties"], c["from_phase"], c["until_phase"]) for c in made] == [
        ("ITALY", ["ITALY", "AUSTRIA"], "S1901M", "F1901M"), ("AUSTRIA", ["ITALY", "AUSTRIA"], "S1901M", "F1901M")]   # FRANCE's term: not theirs


def test_a_proposal_for_a_later_phase_starts_then():
    made = commitments_from({"kind": "proposal", "terms": [KEEP_OUT], "phase": "F1901M"}, sent_in="S1901M", proposer="ITALY", accepter="AUSTRIA")
    assert (made[0]["from_phase"], made[0]["until_phase"]) == ("F1901M", "F1901M")
