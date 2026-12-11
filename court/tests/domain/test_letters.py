from court.domain.letters import for_voice, letter, persona, reply
from court.domain.personality import Personality

PEACE = {"kind": "proposal", "phase": "S1901M", "terms": [{"by": "ITALY", "type": "non_aggression", "toward": "FRANCE"},
                                                          {"by": "FRANCE", "type": "keep_out", "provinces": ["PIE"]}]}


def test_a_proposal_letter_says_every_term_and_the_season_in_words():
    text = letter(PEACE, "ITALY", "FRANCE", Personality())
    assert "I will not move against you" in text and "France will keep out of PIE" in text
    assert "for Spring 1901:" in text and "S1901M" not in text


def test_tone_follows_character():
    assert letter({"kind": "answer", "answer": "refuse"}, "ITALY", "FRANCE", Personality(aggression=0.9)) == "France, No."
    assert "greetings" in letter({"kind": "answer", "answer": "accept"}, "ITALY", "FRANCE", Personality(aggression=0.1))


# --- milestone 5 ---------------------------------------------------------------------------------------------------

BRIEFING = """You are the ruler of ITALY in a game of Diplomacy.

# Your secret ambition: Liberty
Free your house from Austrian overlordship. Never state it openly.

# The interests of your state
Italy's future is the sea.

# Your character
- You want: freedom, and the sea.

# Oaths in force at the start
You are the sworn vassal of AUSTRIA.

# Practical rules
- Every unit should receive an order.
"""


def test_the_voice_gets_character_interests_and_oaths_but_never_the_secret_ambition():
    text = persona(BRIEFING)
    assert "the sea" in text and "sworn vassal of AUSTRIA" in text and "freedom, and the sea" in text
    assert "Liberty" not in text and "overlordship" not in text and "Every unit" not in text


def test_a_briefing_without_those_sections_gives_no_persona():
    assert persona("You are the ruler of ITALY.\n# Your secret ambition: X\nTake Vienna.") == ""


def test_the_voice_is_told_the_names_of_the_places_the_terms_use():
    content = {"kind": "proposal", "terms": [{"by": "ITALY", "type": "keep_out", "provinces": ["PIE", "TYR"]},
                                             {"by": "FRANCE", "type": "move", "unit": "MAR", "target": "SPA"}]}
    names = {"PIE": "Piedmont", "TYR": "Tyrolia", "MAR": "Marseilles", "SPA": "Spain", "VEN": "Venice"}
    text = for_voice("the gist", content, names)
    assert text.startswith("the gist\n") and "Venice" not in text
    assert "MAR = Marseilles, PIE = Piedmont, SPA = Spain, TYR = Tyrolia" in text
    assert for_voice("Agreed.", {"kind": "answer", "answer": "accept"}, names) == \
        "Agreed.\nThis letter accepts the proposal they sent, and offers nothing new."
    assert "refuses the proposal they sent" in for_voice("No.", {"kind": "answer", "answer": "refuse"}, names)
    assert for_voice("We have read your letter.", None, names) == "We have read your letter."


def test_replies_to_free_text_say_what_the_court_decided():
    terms = {"kind": "proposal", "phase": "S1901M", "terms": [{"by": "ITALY", "type": "keep_out", "provinces": ["PIE"]}]}
    restated = reply("restate", terms, "ITALY", "FRANCE", Personality())
    assert "I will keep out of PIE" in restated and "seal" in restated.lower()
    assert "for Spring 1901:" in restated and "S1901M" not in restated
    assert "decline" in reply("refuse", None, "ITALY", "FRANCE", Personality())
    assert "read your letter" in reply("acknowledge", None, "ITALY", "FRANCE", Personality())
