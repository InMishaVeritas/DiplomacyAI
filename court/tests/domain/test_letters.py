from court.domain.letters import letter
from court.domain.personality import Personality

PEACE = {"kind": "proposal", "phase": "S1901M", "terms": [{"by": "ITALY", "type": "non_aggression", "toward": "FRANCE"},
                                                          {"by": "FRANCE", "type": "keep_out", "provinces": ["PIE"]}]}


def test_a_proposal_letter_says_every_term_and_the_phase():
    text = letter(PEACE, "ITALY", "FRANCE", Personality())
    assert "I will not move against you" in text and "France will keep out of PIE" in text and "S1901M" in text


def test_tone_follows_character():
    assert letter({"kind": "answer", "answer": "refuse"}, "ITALY", "FRANCE", Personality(aggression=0.9)) == "France, No."
    assert "greetings" in letter({"kind": "answer", "answer": "accept"}, "ITALY", "FRANCE", Personality(aggression=0.1))
