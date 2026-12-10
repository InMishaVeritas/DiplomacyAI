"""Composition root: the only place that chooses the concrete adjudicator."""
from engine.adapters.paquette import PaquetteAdjudicator
from engine.adapters.sqlite_repository import SqliteGameRepository
from engine.http_app import create_app
from engine.rules_engine import RulesEngine


class PaquetteFactory:
    def new_game(self, map_name: str) -> PaquetteAdjudicator:
        return PaquetteAdjudicator.new_game(map_name)

    def from_snapshot(self, snapshot: dict) -> PaquetteAdjudicator:
        return PaquetteAdjudicator.from_snapshot(snapshot)


def new_engine(map_name: str, seats: list[dict], public_briefing: str = "") -> RulesEngine:
    return RulesEngine.create(PaquetteFactory(), map_name, seats, public_briefing)


def engine_from_dict(d: dict) -> RulesEngine:
    return RulesEngine.from_dict(PaquetteFactory(), d)


def make_engine_app(db_path):
    return create_app(SqliteGameRepository(db_path, PaquetteFactory()))
