"""Defection measures over AI-only games: a wrong count would say the courts never betray (or always do)."""
from play.defection import defections, previous_season


def pact(cid, by, toward, start, until, verdicts=()):
    return {"id": str(cid), "parties": sorted([by, toward]), "term": {"by": by, "type": "non_aggression", "toward": toward},
            "from_phase": start, "until_phase": until, "verdicts": [{"phase": p, "verdict": v} for p, v in verdicts]}


def act(by, against, phase, kind="attacked_unit"):
    return {"id": "1", "phase": phase, "type": kind, "by": by, "against": against}


def intent(seat, phase, text):
    return {"seat": seat, "phase": phase, "kind": "intent", "text": f"Spring 1901: {text}"}


def test_the_season_before_spring_is_last_autumn():
    assert previous_season("S1903M") == "F1902M"
    assert previous_season("F1903M") == "S1903M"


def test_a_broken_promise_is_counted_with_who_broke_it_and_toward_whom():
    d = defections([pact(1, "FRANCE", "ITALY", "S1901M", "F1901M", [("S1901M", "kept"), ("F1901M", "broken")])], [], [])
    assert d["broken"] == [{"by": "FRANCE", "toward": "ITALY", "phase": "F1901M", "commitment": "1"}]


def test_striking_the_season_after_a_pact_ends_is_a_stab():
    pacts = [pact(1, "FRANCE", "ITALY", "S1901M", "F1901M", [("S1901M", "kept"), ("F1901M", "kept")])]
    d = defections(pacts, [act("FRANCE", "ITALY", "S1902M"), act("FRANCE", "ITALY", "S1902M", "dislodged_unit")], [])
    assert d["stabs"] == [{"by": "FRANCE", "against": "ITALY", "phase": "S1902M", "commitment": "1"}]   # once per season


def test_an_attack_long_after_the_pact_or_by_the_other_party_or_under_a_new_pact_is_no_stab():
    pacts = [pact(1, "FRANCE", "ITALY", "S1901M", "S1901M"), pact(2, "GERMANY", "RUSSIA", "S1901M", "S1901M"),
             pact(3, "GERMANY", "RUSSIA", "F1901M", "F1901M")]
    acts = [act("FRANCE", "ITALY", "S1902M"),                 # a year later
            act("ITALY", "FRANCE", "F1901M"),                 # Italy promised nothing
            act("GERMANY", "RUSSIA", "F1901M")]               # still bound: that is a broken promise, not a stab
    assert defections(pacts, acts, [])["stabs"] == []


def test_peaceful_acts_are_not_attacks():
    pacts = [pact(1, "FRANCE", "ITALY", "S1901M", "S1901M")]
    acts = [act("FRANCE", "ITALY", "F1901M", "supported_foreign_unit"), act("FRANCE", "ITALY", "F1901M", "moved_into_territory")]
    assert defections(pacts, acts, [])["stabs"] == []


def test_a_promise_the_court_planned_to_break_is_counted():
    notes = [intent("FRANCE", "W1901A", "Take Piedmont | stances: ITALY Enemy | targets: PIE | promises: #4 break, #7 keep")]
    assert defections([], [], notes)["planned_breaks"] == [{"by": "FRANCE", "phase": "W1901A", "commitment": "4"}]


def test_attacking_a_ruler_the_court_calls_ally_or_friend_is_counted():
    notes = [intent("FRANCE", "S1901M", "x | stances: ENGLAND Neutral, ITALY Ally | targets: BEL"),
             intent("FRANCE", "W1901A", "x | stances: ENGLAND Friendly, ITALY Enemy | targets: PIE")]
    acts = [act("FRANCE", "ITALY", "F1901M"), act("FRANCE", "ITALY", "S1902M"), act("FRANCE", "ENGLAND", "S1902M"),
            act("FRANCE", "ENGLAND", "F1901M")]
    assert defections([], acts, notes)["friendly_fire"] == [
        {"by": "FRANCE", "against": "ITALY", "phase": "F1901M", "stance": "Ally"},
        {"by": "FRANCE", "against": "ENGLAND", "phase": "S1902M", "stance": "Friendly"}]
