"""Order syntax: text in, structured order out. Pure, no map knowledge."""
import pytest

from engine.domain.orders import OrderSyntaxError, parse_order


def test_hold():
    o = parse_order("A ROM H")
    assert (o.unit, o.verb) == ("A ROM", "H")


@pytest.mark.parametrize("text", ["a rom hold", "  A   ROM   H  ", "A ROM HOLD"])
def test_hold_variants_normalise(text):
    assert parse_order(text).text == "A ROM H"


def test_move():
    o = parse_order("A ROM - APU")
    assert (o.unit, o.verb, o.dest, o.via_convoy) == ("A ROM", "-", "APU", False)


@pytest.mark.parametrize("text", ["A ROM-APU", "A ROM -> APU", "a rom - apu"])
def test_move_variants_normalise(text):
    assert parse_order(text).text == "A ROM - APU"


def test_move_via_convoy():
    o = parse_order("A APU - TUN VIA")
    assert (o.dest, o.via_convoy, o.text) == ("TUN", True, "A APU - TUN VIA")


def test_fleet_with_coasts():
    o = parse_order("F STP/SC - BOT")
    assert (o.unit, o.location, o.province, o.dest) == ("F STP/SC", "STP/SC", "STP", "BOT")


def test_support_move():
    o = parse_order("A ROM S A VEN - APU")
    assert (o.verb, o.target_unit, o.dest) == ("S", "A VEN", "APU")


@pytest.mark.parametrize("text", ["A ROM S A VEN", "A ROM S A VEN H"])
def test_support_hold(text):
    o = parse_order(text)
    assert (o.verb, o.target_unit, o.dest, o.text) == ("S", "A VEN", None, "A ROM S A VEN")


def test_convoy():
    o = parse_order("F ION C A APU - TUN")
    assert (o.verb, o.target_unit, o.dest) == ("C", "A APU", "TUN")


def test_retreat_build_disband_waive():
    assert parse_order("A ROM R APU").text == "A ROM R APU"
    assert parse_order("A PAR B").verb == "B"
    assert parse_order("F TRI D").verb == "D"
    assert parse_order("waive").text == "WAIVE"


@pytest.mark.parametrize("text", ["", "ROM - APU", "A ROME - APU", "A ROM X APU", "A ROM S", "F ION C A APU", "X ROM H", "A ROM - APU - NAP"])
def test_bad_syntax(text):
    with pytest.raises(OrderSyntaxError):
        parse_order(text)
