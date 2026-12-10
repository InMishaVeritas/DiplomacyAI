import json
from pathlib import Path

import pytest

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def map_data():
    return json.loads((FIX / "standard_map.json").read_text())


@pytest.fixture(scope="session")
def legal_s1901():
    return json.loads((FIX / "legal_S1901M.json").read_text())


@pytest.fixture
def geo(map_data):
    from court.domain.geography import Geography
    return Geography(map_data)
