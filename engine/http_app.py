"""The engine's internal HTTP interface (/internal/v1). Its only caller is the API service.

Thin: translates HTTP to RulesEngine calls and back. No rule lives here.
"""
from contextlib import AbstractContextManager
from dataclasses import asdict
from typing import Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from engine.domain.ambitions import InvalidCondition
from engine.rules_engine import RulesEngine, SimulationRefused, SubmitRefused, UnknownSeat


class GameRepository(Protocol):
    def create(self, map_name: str, seats: list[dict], public_briefing: str) -> tuple[str, RulesEngine]: ...
    def add(self, engine: RulesEngine) -> str: ...
    def get(self, game_id: str) -> RulesEngine: ...
    def reading(self, game_id: str) -> AbstractContextManager[RulesEngine]: ...
    def save(self, game_id: str, engine: RulesEngine) -> None: ...
    def editing(self, game_id: str) -> AbstractContextManager[RulesEngine]: ...
    def describe_map(self, map_name: str) -> dict: ...
    def map_image(self, map_name: str) -> dict: ...


class GameCreate(BaseModel):
    map: str = "standard"
    seats: list[dict]
    public_briefing: str = ""


class Orders(BaseModel):
    orders: list[str]


class Judge(BaseModel):
    phase: str
    commitments: list[dict]


class Simulate(BaseModel):
    orders: dict[str, list[str]]


class Fork(BaseModel):
    phase: str


def _check_json(check) -> dict:
    return asdict(check) | {"valid": check.valid}


def create_app(repo: GameRepository) -> FastAPI:
    app = FastAPI(title="DiplomacyAI rules engine (internal)")
    P = "/internal/v1"

    @app.exception_handler(KeyError)
    async def not_found(_: Request, e: KeyError):
        return JSONResponse({"code": "NOT_FOUND", "detail": str(e)}, status_code=404)

    @app.exception_handler(UnknownSeat)
    async def unknown_seat(_: Request, e: UnknownSeat):
        return JSONResponse({"code": "UNKNOWN_SEAT", "detail": str(e)}, status_code=404)

    @app.exception_handler(InvalidCondition)
    async def invalid(_: Request, e: InvalidCondition):
        return JSONResponse({"code": "INVALID_REQUEST", "detail": str(e)}, status_code=400)

    @app.post(f"{P}/games", status_code=201)
    def create(body: GameCreate):
        try:
            game_id, _ = repo.create(body.map, body.seats, body.public_briefing)
        except (UnknownSeat, TypeError) as e:
            return JSONResponse({"code": "INVALID_REQUEST", "detail": str(e)}, status_code=400)
        return {"game_id": game_id}

    @app.get(f"{P}/games/{{game_id}}/status")
    def status(game_id: str):
        with repo.reading(game_id) as engine:
            return asdict(engine.status())

    @app.get(f"{P}/games/{{game_id}}/phases")
    def phases(game_id: str):
        with repo.reading(game_id) as engine:
            return engine.phases()

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/view")
    def view(game_id: str, seat: str):
        with repo.reading(game_id) as engine:
            return asdict(engine.view(seat))

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/legal")
    def legal(game_id: str, seat: str):
        with repo.reading(game_id) as engine:
            return engine.legal_orders(seat)

    @app.post(f"{P}/games/{{game_id}}/seats/{{seat}}/check")
    def check(game_id: str, seat: str, body: Orders):
        with repo.reading(game_id) as engine:
            return _check_json(engine.check(seat, body.orders))

    @app.put(f"{P}/games/{{game_id}}/seats/{{seat}}/orders")
    def submit(game_id: str, seat: str, body: Orders):
        with repo.editing(game_id) as engine:
            try:
                check = engine.submit(seat, body.orders)
            except SubmitRefused as refused:          # all or nothing: the game is unchanged
                return JSONResponse(_check_json(refused.check), status_code=422)
        return _check_json(check)

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/orders")
    def submitted(game_id: str, seat: str):
        with repo.reading(game_id) as engine:
            return {"orders": engine.submitted(seat)}

    @app.post(f"{P}/games/{{game_id}}/adjudicate")
    def adjudicate(game_id: str):
        with repo.editing(game_id) as engine:
            result = engine.adjudicate()
        return asdict(result)

    @app.get(f"{P}/games/{{game_id}}/acts")
    def acts(game_id: str):
        with repo.reading(game_id) as engine:
            return [asdict(a) for a in engine.acts()]

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/ambition")
    def ambition(game_id: str, seat: str):
        with repo.reading(game_id) as engine:
            status = engine.ambition(seat)
        return asdict(status) if status else None

    @app.post(f"{P}/games/{{game_id}}/fork", status_code=201)
    def fork(game_id: str, body: Fork):
        with repo.reading(game_id) as engine:
            copy = engine.fork(body.phase)
        return {"game_id": repo.add(copy)}

    @app.post(f"{P}/games/{{game_id}}/judge")
    def judge(game_id: str, body: Judge):
        with repo.reading(game_id) as engine:
            return {"verdicts": engine.judge(body.phase, body.commitments)}

    @app.post(f"{P}/games/{{game_id}}/simulate")
    def simulate(game_id: str, body: Simulate):
        try:
            with repo.reading(game_id) as engine:
                return asdict(engine.simulate(body.orders))
        except SimulationRefused as refused:
            return JSONResponse({seat: _check_json(c) for seat, c in refused.checks.items()}, status_code=422)

    @app.get(f"{P}/maps/{{map_name}}")
    def describe_map(map_name: str):
        return repo.describe_map(map_name)

    @app.get(f"{P}/maps/{{map_name}}/image")
    def map_image(map_name: str):
        return repo.map_image(map_name)

    return app
