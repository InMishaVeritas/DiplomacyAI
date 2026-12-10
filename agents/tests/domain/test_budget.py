import pytest

from agents.domain.budget import BudgetExceeded, CostMeter


def test_meter_adds_up_and_stops_past_the_cap():
    m = CostMeter(cap_usd=1.0)
    m.add(0.6)
    with pytest.raises(BudgetExceeded):
        m.add(0.5)
    assert m.spent == pytest.approx(1.1)
    with pytest.raises(BudgetExceeded):
        m.check()


def test_no_cap_never_stops():
    m = CostMeter(cap_usd=None)
    m.add(100)
    m.check()
