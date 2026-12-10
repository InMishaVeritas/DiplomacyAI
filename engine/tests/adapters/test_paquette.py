"""Contract tests: the Paquette adapter against the real adjudicator, standard map."""
import pytest

from engine.adapters.paquette import PaquetteAdjudicator
from engine.domain.checking import check_orders
from engine.domain.model import Accepted, IssueCode, Rejected


@pytest.fixture
def adj():
    return PaquetteAdjudicator.new_game("standard")


def test_provinces_include_coasts(adj):
    assert {"ROM", "STP", "STP/SC", "STP/NC", "ION"} <= adj.provinces()


def test_opening_board(adj):
    b = adj.board()
    assert b.phase == "S1901M"
    assert sorted(b.units["ITALY"]) == ["A ROM", "A VEN", "F NAP"]
    assert "F STP/SC" in b.units["RUSSIA"]
    assert sorted(b.centres["ITALY"]) == ["NAP", "ROM", "VEN"]


def test_validate_accepts_and_normalises(adj):
    assert adj.validate("ITALY", "A ROM - APU") == Accepted("A ROM - APU")
    assert adj.validate("RUSSIA", "F STP - BOT") == Accepted("F STP/SC - BOT")


@pytest.mark.parametrize("power, order, code", [
    ("ITALY", "A ROM - TUN", IssueCode.NO_CONVOY_PATH),
    ("ITALY", "A ROM - VIE", IssueCode.NOT_ADJACENT),
    ("ITALY", "A ROM - ROM", IssueCode.NOT_ADJACENT),
    ("ITALY", "A VEN S F NAP - ION", IssueCode.SUPPORT_UNREACHABLE),
    ("ITALY", "A ROM S A ROM", IssueCode.SUPPORT_UNREACHABLE),
    ("ITALY", "A ROM S A APU - NAP", IssueCode.NO_SUCH_UNIT),
    ("ITALY", "F NAP C A ROM - TUN", IssueCode.NO_CONVOY_PATH),
])
def test_rejections_are_translated(adj, power, order, code):
    answer = adj.validate(power, order)
    assert isinstance(answer, Rejected)
    assert answer.code == code
    assert answer.reason and "UNIT CANNOT" not in answer.reason   # our wording, not the adjudicator's


def test_validate_never_crashes(adj):
    assert isinstance(adj.validate("ITALY", "WAIVE"), Rejected)


def test_validate_has_no_side_effect_on_submitted_orders(adj):
    adj.set_orders("ITALY", ["A ROM - APU"])
    adj.validate("ITALY", "A VEN - TYR")
    assert adj.current_orders("ITALY") == ["A ROM - APU"]


def test_legal_orders_by_province(adj):
    legal = adj.legal_orders("ITALY")
    assert set(legal) == {"ROM", "NAP", "VEN"}
    assert "A ROM - APU" in legal["ROM"]
    assert "F NAP - ION" in legal["NAP"]


def test_every_legal_order_passes_the_domain_check(adj):
    """Domain pre-checks must never refuse what the adjudicator allows."""
    for power in adj.board().units:
        for orders in adj.legal_orders(power).values():
            for order in orders:
                verdict = check_orders(power, [order], adj).verdicts[0]
                assert verdict.ok, (power, order, verdict)


# --- resolution -----------------------------------------------------------
from engine.domain.model import Dislodgement, OrderOutcome  # noqa: E402


def test_resolve_reports_outcomes_per_power_and_advances(adj):
    adj.set_orders("ITALY", ["A VEN - TRI", "A ROM - VEN"])
    adj.set_orders("AUSTRIA", ["F TRI - ADR", "A VIE - TRI"])
    r = adj.resolve()
    assert r.phase == "S1901M"
    assert OrderOutcome("A VEN - TRI", "bounced") in r.orders["ITALY"]
    assert OrderOutcome("A ROM - VEN", "bounced") in r.orders["ITALY"]
    assert OrderOutcome("F TRI - ADR", "succeeded") in r.orders["AUSTRIA"]
    assert r.board_after.phase == "F1901M"


def test_units_without_orders_appear_as_implicit_holds(adj):
    r = adj.resolve()
    assert OrderOutcome("F NAP H", "succeeded", implicit=True) in r.orders["ITALY"]


def test_dislodgement_names_the_attacker_and_opens_a_retreat_phase():
    adj = PaquetteAdjudicator.new_game("standard")
    adj.place_units({"ITALY": ["A TYR", "A VEN"], "AUSTRIA": ["A TRI"]})
    adj.set_orders("ITALY", ["A VEN - TRI", "A TYR S A VEN - TRI"])
    r = adj.resolve()
    assert r.dislodged == [Dislodgement(unit="A TRI", power="AUSTRIA", attacker_from="VEN", attacker_power="ITALY")]
    assert OrderOutcome("A TRI H", "dislodged", implicit=True) in r.orders["AUSTRIA"]
    after = r.board_after
    assert after.phase == "S1901R"
    assert after.dislodged == {"AUSTRIA": ["A TRI"]}
    assert set(adj.legal_orders("AUSTRIA")["TRI"]) == {"A TRI R SER", "A TRI R ALB", "A TRI D"}


def test_waive_is_accepted_in_an_adjustment_phase_with_builds_owed():
    adj = PaquetteAdjudicator.new_game("standard")
    adj.set_orders("AUSTRIA", ["A BUD - SER"])
    adj.resolve()
    adj.resolve()   # F1901M, Serbia stays Austrian -> W1901A with one build
    assert adj.board().phase == "W1901A"
    assert adj.validate("AUSTRIA", "WAIVE") == Accepted("WAIVE")


def test_home_centres(adj):
    assert sorted(adj.home_centres("ITALY")) == ["NAP", "ROM", "VEN"]


def test_builds_owed_in_adjustment_phase():
    adj = PaquetteAdjudicator.new_game("standard")
    assert adj.builds_owed("AUSTRIA") == 0          # not an adjustment phase
    adj.set_orders("AUSTRIA", ["A BUD - SER"])
    adj.resolve()
    adj.resolve()
    assert adj.builds_owed("AUSTRIA") == 1
    assert adj.builds_owed("ITALY") == 0


def test_snapshot_restores_an_identical_game():
    import json
    adj = PaquetteAdjudicator.new_game("standard")
    adj.set_orders("AUSTRIA", ["A BUD - SER"])
    adj.resolve()
    snap = json.loads(json.dumps(adj.snapshot()))     # must survive a trip through a database
    copy = PaquetteAdjudicator.from_snapshot(snap)
    assert copy.board() == adj.board()
    copy.set_orders("ITALY", ["A VEN - TYR"])
    assert adj.current_orders("ITALY") == []           # independent games


def test_describe_map(adj):
    m = adj.describe_map()
    by_id = {p["id"]: p for p in m["provinces"]}
    assert by_id["ION"]["kind"] == "sea" and by_id["ION"]["supply_centre"] is False
    assert by_id["ION"]["name"] == "Ionian Sea"
    assert by_id["MUN"]["kind"] == "land" and by_id["MUN"]["fleet_adjacent"] == []
    assert by_id["STP"]["coasts"] == ["STP/NC", "STP/SC"]
    assert "BOT" in by_id["STP"]["fleet_adjacent"]
    assert "TUN" not in by_id["APU"]["army_adjacent"]
    assert len([p for p in m["provinces"] if p["supply_centre"]]) == 34


def test_a_build_that_happens_is_reported_as_succeeded():
    """Found in the first DeepSeek game: every build was reported 'void' although the units appeared."""
    adj = PaquetteAdjudicator.new_game("standard")
    adj.set_orders("AUSTRIA", ["A BUD - SER"])
    adj.resolve()
    adj.resolve()
    adj.set_orders("AUSTRIA", ["A BUD B"])
    r = adj.resolve()
    assert r.orders["AUSTRIA"] == [OrderOutcome("A BUD B", "succeeded")]
    assert "A BUD" in r.board_after.units["AUSTRIA"]


def test_legal_orders_follow_the_phase(adj):
    """Possible orders are computed once per phase: after resolution they must be the new phase's."""
    assert "A VEN - TRI" in adj.legal_orders("ITALY")["VEN"]
    adj.set_orders("ITALY", ["A VEN - TYR"])
    assert adj.legal_orders("ITALY")["VEN"] == adj.legal_orders("ITALY")["VEN"]       # setting orders changes nothing
    adj.resolve()
    legal = adj.legal_orders("ITALY")
    assert "VEN" not in legal and "A TYR - MUN" in legal["TYR"]


# --- the map's picture (for clients): shapes, unit places, centres, labels, in one coordinate space -------------

@pytest.fixture(scope="module")
def image():
    return PaquetteAdjudicator.new_game("standard").map_image()


def test_every_province_has_a_shape_and_a_place_for_a_unit(adj, image):
    provinces = {p["id"] for p in adj.describe_map()["provinces"]}
    assert {s["province"] for s in image["shapes"] if s["province"]} == provinces      # old names (GOL...) resolved
    coasts = {c for p in adj.describe_map()["provinces"] for c in p["coasts"]}
    assert set(image["units"]) == provinces | coasts                                   # a fleet on STP/SC has its own spot


def test_centres_labels_and_frame(adj, image):
    centres = {p["id"] for p in adj.describe_map()["provinces"] if p["supply_centre"]}
    assert set(image["centres"]) == centres
    assert {l["text"] for l in image["labels"]} >= {"VEN", "ADR", "SWI"}
    x, y, w, h = image["view_box"]
    for px, py in [*image["units"].values(), *image["centres"].values()]:
        assert x <= px <= x + w and y <= py <= y + h


def test_shapes_are_drawable_paths_in_the_same_space(image):
    ven = next(s for s in image["shapes"] if s["province"] == "VEN")
    assert ven["kind"] in ("land", "coast") and ven["d"].startswith("M ")
    assert next(s for s in image["shapes"] if s["province"] == "ADR")["kind"] == "sea"
    assert next(s for s in image["shapes"] if s["province"] == "SWI")["kind"] == "impassable"
    first = [float(v) for v in ven["d"].split()[1:3]]
    ux, uy = image["units"]["VEN"]
    assert abs(first[0] - ux) < 120 and abs(first[1] - uy) < 120          # the shape was moved into the units' space
