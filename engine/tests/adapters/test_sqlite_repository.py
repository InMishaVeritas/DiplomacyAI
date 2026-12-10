"""Games stay loaded between calls (one engine process per database); every change is still written through."""
import pytest

from engine.wiring import PaquetteFactory
from engine.adapters.sqlite_repository import SqliteGameRepository
from engine.rules_engine import RulesEngine

SEATS = [{"seat": "MILAN", "power": "ITALY"}, {"seat": "VIENNA", "power": "AUSTRIA"}]


@pytest.fixture
def repo(tmp_path):
    return SqliteGameRepository(tmp_path / "e.db", PaquetteFactory())


def test_a_game_is_loaded_once(repo, monkeypatch):
    gid, _ = repo.create("standard", SEATS, "")
    loads = []
    real = RulesEngine.from_dict.__func__
    monkeypatch.setattr(RulesEngine, "from_dict", classmethod(lambda cls, *a: loads.append(1) or real(cls, *a)))
    for _ in range(3):
        with repo.reading(gid) as engine:
            engine.status()
    with repo.editing(gid) as engine:
        engine.submit("MILAN", ["A VEN - TYR"])
    assert len(loads) == 0                     # created here: already in memory


def test_edits_are_seen_by_reads_and_by_a_restarted_process(repo, tmp_path):
    gid, _ = repo.create("standard", SEATS, "")
    with repo.editing(gid) as engine:
        engine.submit("MILAN", ["A VEN - TYR"])
        engine.adjudicate()
    with repo.reading(gid) as engine:
        assert engine.status().phase == "F1901M"
    restarted = SqliteGameRepository(tmp_path / "e.db", PaquetteFactory())
    with restarted.reading(gid) as engine:
        assert engine.status().phase == "F1901M"


def test_a_failed_edit_leaves_nothing_behind(repo):
    gid, _ = repo.create("standard", SEATS, "")
    with pytest.raises(RuntimeError):
        with repo.editing(gid) as engine:
            engine.submit("MILAN", ["A VEN - TYR"])
            raise RuntimeError("crash mid-edit")
    with repo.reading(gid) as engine:
        assert engine.submitted("MILAN") == []


def test_an_unknown_game(repo):
    with pytest.raises(KeyError):
        with repo.reading("nope"):
            pass
