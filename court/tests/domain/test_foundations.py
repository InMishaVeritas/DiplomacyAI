"""Personality as numbers, the trust ledger, and the map as data."""
import pytest

from court.domain.ledger import Ledger
from court.domain.personality import Personality


# --- personality --------------------------------------------------------------------

def test_personality_from_scenario_data_with_defaults():
    p = Personality.from_dict({"risk": 0.8, "word": 0.3, "targets": {"TUN": 2.0}})
    assert (p.risk, p.word, p.grudge_half_life, p.targets) == (0.8, 0.3, 4.0, {"TUN": 2.0})
    with pytest.raises(ValueError):
        Personality.from_dict({"risk": 1.5})


# --- ledger ---------------------------------------------------------------------------

def test_broken_promises_and_attacks_cost_trust_kept_ones_and_help_earn_it():
    led = Ledger(me="ITALY", half_life=4.0)
    led.verdict(by="AUSTRIA", verdict="kept")
    led.verdict(by="FRANCE", verdict="broken")
    led.verdict(by="ITALY", verdict="broken")                      # my own word does not change my trust in others
    led.act({"type": "attacked_unit", "by": "TURKEY", "against": "ITALY"})
    led.act({"type": "supported_foreign_unit", "by": "AUSTRIA", "beneficiary": "ITALY"})
    led.act({"type": "attacked_unit", "by": "FRANCE", "against": "GERMANY"})   # not about me
    led.act({"type": "supported_foreign_unit", "by": "TURKEY", "beneficiary": "RUSSIA"})   # helping someone else
    assert led.score("AUSTRIA") > 0 > led.score("TURKEY") > led.score("FRANCE")
    assert set(led.scores) == {"AUSTRIA", "FRANCE", "TURKEY"}


def test_grudges_fade_at_the_personality_rate():
    short, long_ = Ledger(me="ITALY", half_life=1.0), Ledger(me="ITALY", half_life=8.0)
    for led in (short, long_):
        led.act({"type": "captured_centre", "by": "FRANCE", "against": "ITALY"})
        led.decay(phases=4)
    assert abs(short.score("FRANCE")) < abs(long_.score("FRANCE"))


def test_stance_levels_and_starting_relations():
    led = Ledger(me="ITALY", half_life=4.0, start={"AUSTRIA": 0.6})
    assert led.stance("AUSTRIA") == "Ally" and led.stance("FRANCE") == "Neutral"
    led.act({"type": "captured_centre", "by": "FRANCE", "against": "ITALY"})
    led.act({"type": "dislodged_unit", "by": "FRANCE", "against": "ITALY"})
    assert led.stance("FRANCE") == "Enemy"
    assert Ledger.from_dict(led.to_dict()).scores == led.scores


# --- geography -------------------------------------------------------------------------

def test_neighbours_by_unit_type(geo):
    assert "TUN" not in geo.neighbours("A NAP") and "ION" in geo.neighbours("F NAP")
    assert "TRI" in geo.neighbours("A VEN") and "ADR" not in geo.neighbours("A VEN")
    assert geo.neighbours("F STP/SC") == geo.neighbours("F STP")


def test_distances_ignore_who_is_where(geo):
    assert geo.distance("A ROM", "VEN") == 1 and geo.distance("A ROM", "TRI") == 2
    assert geo.distance("A ROM", "TUN") is None                    # an army cannot walk to Tunis
    assert geo.distance("F NAP", "TUN") == 2
    assert geo.distance("F MAO", "SPA/NC") == 1                    # a coast is its province


def test_supply_centres_and_homes(geo):
    assert len(geo.centres) == 34 and "TUN" in geo.centres and "TYR" not in geo.centres
    assert geo.homes["ITALY"] == ["NAP", "ROM", "VEN"]


def test_help_given_to_someone_else_earns_no_trust():
    led = Ledger(me="ITALY", half_life=4.0)
    led.act({"type": "supported_foreign_unit", "by": "TURKEY", "beneficiary": "RUSSIA"})
    assert led.scores == {}
