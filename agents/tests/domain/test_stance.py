"""The agent's standing view: its goals and how it regards each other ruler, restated after each result."""
from agents.domain.stance import LEVELS, Stance, parse_reflection


def test_the_entry_and_the_stance_are_read_from_a_reflection():
    text = """Austria took Greece with my help.

GOALS:
- Take Tunis this year
- Keep Austria content

RELATIONSHIPS: AUSTRIA=Ally, FRANCE=Neutral, TURKEY=unfriendly, RUSSIA=Rival"""
    entry, stance = parse_reflection(text, Stance())
    assert entry == "Austria took Greece with my help."
    assert stance.goals == ["Take Tunis this year", "Keep Austria content"]
    assert stance.relationships == {"AUSTRIA": "Ally", "FRANCE": "Neutral", "TURKEY": "Unfriendly"}   # unknown level dropped


def test_without_a_stance_block_the_previous_stance_is_kept():
    before = Stance(goals=["Hold Venice"], relationships={"AUSTRIA": "Friendly"})
    entry, stance = parse_reflection("Nothing changed.", before)
    assert (entry, stance) == ("Nothing changed.", before)


def test_relationships_update_only_what_is_named():
    before = Stance(goals=["a"], relationships={"AUSTRIA": "Friendly", "FRANCE": "Neutral"})
    _, stance = parse_reflection("x\nRELATIONSHIPS: AUSTRIA=Enemy", before)
    assert stance.relationships == {"AUSTRIA": "Enemy", "FRANCE": "Neutral"} and stance.goals == ["a"]


def test_markdown_decoration_is_tolerated():
    _, stance = parse_reflection("x\n**GOALS:**\n1. Take Tunis\n**RELATIONSHIPS:** AUSTRIA = Ally; FRANCE: Enemy", Stance())
    assert stance.goals == ["Take Tunis"] and stance.relationships == {"AUSTRIA": "Ally", "FRANCE": "Enemy"}


def test_render():
    s = Stance(goals=["Take Tunis"], relationships={"FRANCE": "Neutral", "AUSTRIA": "Ally"})
    assert s.render() == "Your goals:\n- Take Tunis\nHow you regard the others: AUSTRIA Ally, FRANCE Neutral"
    assert Stance().render() == "Your goals: none set yet."
    assert LEVELS == ("Enemy", "Unfriendly", "Neutral", "Friendly", "Ally")
