"""ADR-002 milestone 6: posture. The court's judgement of the moment (stance per ruler, this year's targets, which
promises to keep) between its memory (the ledger) and its decisions (diplomacy, strategy). By rules it is exactly
the ledger and the character; by a model it is checked and bounded by the court."""
import json

import pytest

from court.domain.diplomacy import answer
from court.domain.ledger import Ledger
from court.domain.personality import Personality
from court.domain.posture import (MAX_TARGETS, Judgement, Posture, from_counsel, kept, needs_posture, personality_with,
                                  situation_text)
from court.domain.strategy import Situation, choose_orders
from court.tests.conftest import FIX

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]
PLACES = {"TRI": "Trieste", "TYR": "Tyrolia", "VEN": "Venice", "TUN": "Tunis", "PIE": "Piedmont", "MUN": "Munich"}


@pytest.fixture(scope="module")
def opening():
    return json.loads((FIX / "view_ITALY_S1901M.json").read_text())["board"]


@pytest.fixture
def sit(geo, opening, legal_s1901):
    return Situation(me="ITALY", phase="S1901M", board=opening, legal=legal_s1901["ITALY"], builds_allowed=0,
                     power_of={p: p for p in POWERS}, geo=geo)


def ledger(**start):
    return Ledger(me="ITALY", half_life=4.0, start=start)


# --- the rules posture is today's court -----------------------------------------------------------------------------

def test_the_rules_posture_is_the_ledger_and_the_character():
    led = ledger(FRANCE=-0.6, AUSTRIA=0.4)
    judged = Judgement(led, Posture())
    assert judged.stance("FRANCE") == "Enemy" and judged.stance("AUSTRIA") == "Ally" and judged.stance("TURKEY") == "Neutral"
    p = Personality(targets={"TUN": 2.0})
    assert personality_with(p, Posture()) == p
    deals = [{"id": "1", "term": {"by": "ITALY", "type": "hold"}}, {"id": "2", "term": {"by": "ITALY", "type": "keep_out"}}]
    assert kept(deals, Posture()) == [d["term"] for d in deals]


# --- a model's posture, checked by the court ------------------------------------------------------------------------

def advise(**raw):
    return from_counsel(raw, ledger(FRANCE=-0.6, AUSTRIA=0.4), "ITALY", POWERS, PLACES, {"7", "9"})


def test_a_stance_moves_at_most_two_levels_from_what_the_facts_say():
    p = advise(stances={"FRANCE": "Ally", "AUSTRIA": "Enemy", "TURKEY": "Friendly"})
    assert p.stances == {"FRANCE": "Neutral", "AUSTRIA": "Neutral", "TURKEY": "Friendly"}
    assert p.source == "model"


def test_names_the_court_does_not_know_are_dropped():
    p = advise(stances={"SPAIN": "Ally", "ITALY": "Ally", "TURKEY": "Fond"}, targets=["TRI", "XXX", "TRI"],
               promises=[{"id": "7", "decision": "break"}, {"id": "8", "decision": "break"}, {"id": "9", "decision": "maybe"}],
               intent="  Strike Trieste while Vienna looks east.  ")
    assert p.stances == {} and p.targets == ("TRI",) and p.promises == {"7": "break"}
    assert p.intent == "Strike Trieste while Vienna looks east."


def test_at_most_four_targets_and_a_short_intent():
    p = advise(targets=list(PLACES), intent="x" * 1000)
    assert len(p.targets) == MAX_TARGETS and len(p.intent) <= 300


def test_a_centre_already_held_is_no_target():
    """Seen in the AI-only games: the model named its own home centres, wasting the targets on places it held."""
    p = from_counsel({"targets": ["VEN", "TRI", "TUN"]}, ledger(), "ITALY", POWERS, PLACES, set(), held={"VEN", "TUN"})
    assert p.targets == ("TRI",)


def test_an_unshaped_answer_is_the_rules_posture():
    assert advise(stances="all friends", targets="TRI", promises=None) == Posture(source="model")


# --- what a posture changes -----------------------------------------------------------------------------------------

def test_a_posture_stance_decides_an_alliance_the_ledger_alone_would_refuse(sit):
    offer = {"id": 3, "sender": "TURKEY", "phase": "S1901M", "content": {"kind": "proposal", "terms": [
        {"by": "ITALY", "type": "alliance", "toward": "TURKEY", "against": "AUSTRIA"}]}}
    assert answer(offer, sit, Personality(), ledger())["content"]["answer"] == "refuse"
    judged = Judgement(ledger(), Posture(stances={"TURKEY": "Ally"}))
    assert answer(offer, sit, Personality(), judged)["content"]["answer"] == "accept"


def test_this_years_targets_draw_the_armies(sit):
    p = Personality(aggression=0.6, word=1.0)
    plain = choose_orders(sit, p, ledger())
    aimed = choose_orders(sit, personality_with(p, Posture(targets=("TYR",))), ledger())
    assert "A VEN - TYR" not in plain and "A VEN - TYR" in aimed


def test_a_promise_marked_break_no_longer_binds_the_orders():
    deals = [{"id": "7", "term": {"by": "ITALY", "type": "keep_out", "provinces": ["TRI"]}},
             {"id": "9", "term": {"by": "ITALY", "type": "hold", "unit": "VEN"}}]
    assert kept(deals, Posture(promises={"7": "break", "9": "keep"})) == [deals[1]["term"]]


# --- when to ask ----------------------------------------------------------------------------------------------------

def test_the_court_takes_counsel_at_the_start_each_winter_and_on_alarms_once_per_season():
    assert needs_posture("S1901M", last=None, alarms=set())
    assert not needs_posture("F1901M", last="S1901M", alarms=set())
    assert needs_posture("W1901A", last="F1901M", alarms=set())
    assert needs_posture("S1902M", last="W1901A", alarms={"AUSTRIA broke a promise to you"})
    assert not needs_posture("S1902M", last="S1902M", alarms={"a new offer"})


# --- what the counsel is told ---------------------------------------------------------------------------------------

def test_the_situation_gives_board_trust_facts_promises_and_offers():
    board = {"ITALY": {"units": ["A VEN", "F NAP"], "centres": ["VEN", "NAP", "ROM"]},
             "AUSTRIA": {"units": ["A VIE"], "centres": ["VIE", "BUD", "TRI", "SER"]}}
    deals = [{"id": "7", "term": {"by": "ITALY", "type": "keep_out", "provinces": ["TRI"]}, "parties": ["ITALY", "AUSTRIA"],
              "until_phase": "F1901M"}]
    offers = [{"sender": "TURKEY", "content": {"kind": "proposal", "terms": [
        {"by": "ITALY", "type": "alliance", "toward": "TURKEY", "against": "AUSTRIA"}]}}]
    text = situation_text("ITALY", "W1901A", board, ledger(AUSTRIA=0.4, FRANCE=-0.6), ["F1901M: FRANCE captured your centre TUN"],
                          deals, offers, last_intent="Keep Austria close.", places=PLACES)
    for part in ("Winter 1901", "ITALY 3", "AUSTRIA 4", "A VEN", "AUSTRIA: Ally", "FRANCE: Enemy",
                 "FRANCE captured your centre TUN", "#7", "I will keep out of TRI", "Trieste", "TURKEY",
                 "I will stand with Turkey against Austria", "Keep Austria close."):
        assert part in text, part
