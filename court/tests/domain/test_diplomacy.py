"""What the court proposes and what it accepts: trust, character and its own plans decide."""
import json

import pytest

from court.domain.diplomacy import answer, consider_letter, proposals
from court.domain.ledger import Ledger
from court.domain.personality import Personality
from court.domain.strategy import Situation
from court.tests.conftest import FIX

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]


@pytest.fixture(scope="module")
def opening():
    return json.loads((FIX / "view_ITALY_S1901M.json").read_text())["board"]


@pytest.fixture
def sit(geo, opening, legal_s1901):
    return Situation(me="ITALY", phase="S1901M", board=opening, legal=legal_s1901["ITALY"], builds_allowed=0,
                     power_of={p: p for p in POWERS}, geo=geo)


def ledger(**start):
    return Ledger(me="ITALY", half_life=4.0, start=start)


def peace_from(seat, phase="S1901M"):
    return {"id": 7, "sender": seat, "phase": phase, "content": {"kind": "proposal", "terms": [
        {"by": seat, "type": "non_aggression", "toward": "ITALY"}, {"by": "ITALY", "type": "non_aggression", "toward": seat}]}}


def test_peace_is_offered_to_neighbours_it_does_not_mean_to_attack(sit):
    out = proposals(sit, Personality(aggression=0.0), ledger(), committed_with=set())
    assert sorted(m["to"] for m in out) == ["AUSTRIA", "FRANCE", "GERMANY"]    # within two steps of an Italian unit
    terms = out[0]["content"]["terms"]
    assert out[0]["content"]["kind"] == "proposal" and {t["by"] for t in terms} == {"ITALY", out[0]["to"]}
    assert all(t["type"] == "non_aggression" for t in terms)


def test_no_offer_to_enemies_to_partners_already_bound_or_to_a_target(sit):
    assert [m["to"] for m in proposals(sit, Personality(aggression=0.0), ledger(FRANCE=-0.6, GERMANY=-0.6), {"AUSTRIA"})] == []
    hawk = Personality(aggression=1.0, word=1.0, targets={"TRI": 2.0})
    assert "AUSTRIA" not in [m["to"] for m in proposals(sit, hawk, ledger(), set())]


def test_a_liar_offers_peace_to_the_one_it_will_stab(sit):
    snake = Personality(aggression=1.0, word=0.0, targets={"TRI": 2.0})
    assert "AUSTRIA" in [m["to"] for m in proposals(sit, snake, ledger(), set())]


def test_peace_is_accepted_from_the_trusted_and_refused_from_enemies(sit):
    assert answer(peace_from("FRANCE"), sit, Personality(), ledger())["content"] == {"kind": "answer", "answer": "accept"}
    no = answer(peace_from("FRANCE"), sit, Personality(), ledger(FRANCE=-0.6))
    assert no["content"]["answer"] == "refuse" and no["reply_to"] == 7 and no["to"] == "FRANCE"


def test_a_proposal_that_costs_the_plan_is_refused_by_the_honest_accepted_by_the_liar(sit):
    hawk = Personality(aggression=1.0, word=1.0, targets={"TRI": 2.0})
    assert answer(peace_from("AUSTRIA"), sit, hawk, ledger())["content"]["answer"] == "refuse"
    snake = Personality(aggression=1.0, word=0.0, targets={"TRI": 2.0})
    assert answer(peace_from("AUSTRIA"), sit, snake, ledger())["content"]["answer"] == "accept"


def test_alliances_only_with_allies(sit):
    offer = {"id": 3, "sender": "FRANCE", "phase": "S1901M", "content": {"kind": "proposal", "terms": [
        {"by": "ITALY", "type": "alliance", "toward": "FRANCE", "against": "AUSTRIA"}]}}
    assert answer(offer, sit, Personality(), ledger())["content"]["answer"] == "refuse"
    assert answer(offer, sit, Personality(), ledger(FRANCE=0.6))["content"]["answer"] == "accept"


def test_a_promised_order_is_given_only_to_friends(sit):
    offer = {"id": 4, "sender": "FRANCE", "phase": "S1901M", "content": {"kind": "proposal", "terms": [
        {"by": "ITALY", "type": "hold", "unit": "VEN"}]}}
    assert answer(offer, sit, Personality(), ledger())["content"]["answer"] == "refuse"
    assert answer(offer, sit, Personality(), ledger(FRANCE=0.2))["content"]["answer"] == "accept"


# --- milestone 5: a free-text letter, as the ear read it ----------------------------------------------------------

LETTER = {"id": 12, "sender": "FRANCE", "phase": "S1901M", "to": ["ITALY"], "text": "Stay out of Piedmont and I leave you be."}


def read_as(*terms):
    return {"kind": "proposal", "phase": "S1901M", "terms": list(terms)}


def test_agreeing_to_a_free_text_proposal_is_restating_it_for_the_writer_to_seal(sit):
    read = read_as({"by": "ITALY", "type": "keep_out", "provinces": ["PIE"]}, {"by": "FRANCE", "type": "non_aggression", "toward": "ITALY"})
    out = consider_letter(read, LETTER, sit, Personality(), ledger())
    assert out["to"] == "FRANCE" and out["reply_to"] == 12 and out["say"] == "restate"
    assert out["content"] == {"kind": "proposal", "phase": "S1901M", "terms": read["terms"]}


def test_a_free_text_proposal_from_an_enemy_is_refused_in_words_only(sit):
    read = read_as({"by": "FRANCE", "type": "non_aggression", "toward": "ITALY"})
    out = consider_letter(read, LETTER, sit, Personality(), ledger(FRANCE=-0.6))
    assert out == {"to": "FRANCE", "reply_to": 12, "content": None, "say": "refuse"}


def test_a_letter_that_proposes_nothing_is_acknowledged(sit):
    assert consider_letter(None, LETTER, sit, Personality(), ledger())["say"] == "acknowledge"


def test_a_term_about_a_third_seat_is_dropped_never_redirected(sit):
    """A misread "neither of us attacks Austria" must not become "neither of us attacks the other"."""
    read = read_as({"by": "FRANCE", "type": "non_aggression", "toward": "AUSTRIA"},
                   {"by": "ITALY", "type": "non_aggression", "toward": "AUSTRIA"})
    assert consider_letter(read, LETTER, sit, Personality(), ledger())["say"] == "acknowledge"


def test_terms_the_court_cannot_check_are_dropped_before_it_decides(sit):
    read = read_as({"by": "GERMANY", "type": "hold", "unit": "KIE"},               # a third seat cannot be bound here
                   {"by": "ITALY", "type": "keep_out", "provinces": ["XXX"]},      # no such place
                   {"by": "ITALY", "type": "move", "unit": "VEN"},                 # a move with nowhere to go
                   {"by": "FRANCE", "type": "non_aggression"})                     # the partner is the other writer
    out = consider_letter(read, LETTER, sit, Personality(), ledger())
    assert out["content"]["terms"] == [{"by": "FRANCE", "type": "non_aggression", "toward": "ITALY"}]
    assert consider_letter(read_as({"by": "GERMANY", "type": "hold"}), LETTER, sit, Personality(), ledger())["say"] == "acknowledge"
