"""Checking a seat's order set: domain pre-checks, then the adjudicator's verdict, with reasons and suggestions."""
from engine.domain.checking import check_orders
from engine.domain.model import Board, IssueCode
from engine.tests.domain.fakes import FakeAdjudicator

PROVINCES = {"ROM", "NAP", "VEN", "APU", "TUS", "TUN", "ION", "VIE", "TRI", "STP", "STP/SC", "BOT", "PAR"}


def movement_board():
    return Board(phase="S1901M", units={"ITALY": ["A ROM", "F NAP", "A VEN"], "AUSTRIA": ["A VIE"], "RUSSIA": ["F STP/SC"]},
                 centres={"ITALY": ["ROM", "NAP", "VEN"]})


def adjudicator(**kw):
    return FakeAdjudicator(movement_board(), PROVINCES, **kw)


def test_valid_set_uses_the_adjudicators_normalised_text():
    adj = adjudicator(accepts={"ITALY": {"A ROM - APU": "A ROM - APU", "F NAP - ION": "F NAP - ION", "A VEN H": "A VEN H"}})
    result = check_orders("ITALY", ["a rom-apu", "F NAP - ION", "A VEN HOLD"], adj)
    assert result.valid
    assert [v.normalised for v in result.verdicts] == ["A ROM - APU", "F NAP - ION", "A VEN H"]
    assert [v.order for v in result.verdicts] == ["a rom-apu", "F NAP - ION", "A VEN HOLD"]


def test_bad_syntax_is_rejected_without_asking_the_adjudicator():
    adj = adjudicator()
    v = check_orders("ITALY", ["move rome to apulia"], adj).verdicts[0]
    assert (v.ok, v.code) == (False, IssueCode.BAD_SYNTAX)
    assert adj.validated == []


def test_unknown_province():
    v = check_orders("ITALY", ["A ROM - XYZ"], adjudicator()).verdicts[0]
    assert v.code == IssueCode.UNKNOWN_PROVINCE
    assert "XYZ" in v.reason


def test_no_unit_there():
    v = check_orders("ITALY", ["A APU - NAP"], adjudicator()).verdicts[0]
    assert v.code == IssueCode.NO_SUCH_UNIT


def test_someone_elses_unit():
    v = check_orders("ITALY", ["A VIE - TRI"], adjudicator()).verdicts[0]
    assert v.code == IssueCode.NOT_YOUR_UNIT
    assert "AUSTRIA" not in v.reason   # the owner is visible on the board, but a verdict never leaks more than needed


def test_wrong_unit_type():
    v = check_orders("ITALY", ["F ROM - TUS"], adjudicator()).verdicts[0]
    assert v.code == IssueCode.WRONG_UNIT_TYPE
    assert "A ROM" in v.reason


def test_unit_found_by_province_whatever_the_coast_written():
    adj = FakeAdjudicator(movement_board(), PROVINCES, accepts={"RUSSIA": {"F STP - BOT": "F STP/SC - BOT"}})
    v = check_orders("RUSSIA", ["F STP - BOT"], adj).verdicts[0]
    assert (v.ok, v.normalised) == (True, "F STP/SC - BOT")


def test_second_order_for_the_same_unit_is_a_duplicate():
    adj = adjudicator(accepts={"ITALY": {"A ROM - APU": "A ROM - APU"}})
    result = check_orders("ITALY", ["A ROM - APU", "A ROM - TUS"], adj)
    assert result.verdicts[0].ok
    assert result.verdicts[1].code == IssueCode.DUPLICATE_UNIT
    assert not result.valid


def test_adjudicator_rejection_is_passed_through():
    adj = adjudicator(rejects={"ITALY": {"A ROM - TUN": (IssueCode.NO_CONVOY_PATH, "no fleet to convoy it")}})
    v = check_orders("ITALY", ["A ROM - TUN"], adj).verdicts[0]
    assert (v.ok, v.code, v.reason) == (False, IssueCode.NO_CONVOY_PATH, "no fleet to convoy it")


def test_suggestions_prefer_the_same_destination_then_the_same_kind_of_order():
    legal = {"ITALY": {"ROM": ["A ROM H", "A ROM S A VEN - TUS", "A ROM - APU", "A ROM - TUS", "A ROM - NAP"]}}
    adj = adjudicator(legal=legal, rejects={"ITALY": {"A ROM - TUN": (IssueCode.NO_CONVOY_PATH, "x")}})
    v = check_orders("ITALY", ["A ROM - TUN"], adj).verdicts[0]
    assert v.suggestions[0].startswith("A ROM - ")
    assert len(v.suggestions) <= 3
    legal2 = {"ITALY": {"ROM": ["A ROM H", "A ROM - APU", "A ROM S A VEN - TUS", "A ROM - TUS"]}}
    adj2 = adjudicator(legal=legal2)
    v2 = check_orders("ITALY", ["A ROM - TUS VIA"], adj2).verdicts[0]
    assert v2.suggestions[0] == "A ROM - TUS"


def test_no_suggestions_for_a_unit_that_is_not_yours():
    v = check_orders("ITALY", ["A VIE - TRI"], adjudicator(legal={"ITALY": {"ROM": ["A ROM H"]}})).verdicts[0]
    assert v.suggestions == []


def test_units_without_order_are_listed_and_will_hold():
    adj = adjudicator(accepts={"ITALY": {"A ROM - APU": "A ROM - APU"}})
    result = check_orders("ITALY", ["A ROM - APU"], adj)
    assert result.units_without_order == ["F NAP", "A VEN"]


def test_a_build_needs_no_existing_unit():
    board = Board(phase="W1901A", units={"FRANCE": ["A MAR"]}, centres={"FRANCE": ["PAR", "MAR", "BRE", "SPA"]})
    adj = FakeAdjudicator(board, PROVINCES, accepts={"FRANCE": {"A PAR B": "A PAR B"}})
    result = check_orders("FRANCE", ["A PAR B"], adj)
    assert result.valid
    assert result.units_without_order == []   # adjustment phases: unordered units are not a problem


def test_a_retreat_needs_a_dislodged_unit():
    board = Board(phase="F1901R", units={"ITALY": ["A ROM"]}, centres={}, dislodged={"ITALY": ["F NAP"]})
    adj = FakeAdjudicator(board, PROVINCES, accepts={"ITALY": {"F NAP R ION": "F NAP R ION"}})
    assert check_orders("ITALY", ["F NAP R ION"], adj).valid
    assert check_orders("ITALY", ["A ROM R APU"], adj).verdicts[0].code == IssueCode.NO_SUCH_UNIT


def test_empty_set_is_valid_and_everything_holds():
    result = check_orders("ITALY", [], adjudicator())
    assert result.valid
    assert result.units_without_order == ["A ROM", "F NAP", "A VEN"]


def test_order_kinds_must_fit_the_phase():
    adj = adjudicator()
    for text in ["WAIVE", "A PAR B", "A ROM R APU", "A ROM D"]:
        v = check_orders("ITALY", [text], adj).verdicts[0]
        assert v.code == IssueCode.WRONG_PHASE_TYPE, text
        assert "movement" in v.reason
    assert adj.validated == []


def test_moves_are_refused_in_an_adjustment_phase():
    board = Board(phase="W1901A", units={"ITALY": ["A ROM"]}, centres={})
    v = check_orders("ITALY", ["A ROM - APU"], FakeAdjudicator(board, PROVINCES)).verdicts[0]
    assert v.code == IssueCode.WRONG_PHASE_TYPE
    assert "adjustment" in v.reason
