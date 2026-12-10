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
    def save(self, game_id: str, engine: RulesEngine) -> None: ...
    def editing(self, game_id: str) -> AbstractContextManager[RulesEngine]: ...
    def describe_map(self, map_name: str) -> dict: ...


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
        return asdict(repo.get(game_id).status())

    @app.get(f"{P}/games/{{game_id}}/phases")
    def phases(game_id: str):
        return repo.get(game_id).phases()

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/view")
    def view(game_id: str, seat: str):
        return asdict(repo.get(game_id).view(seat))

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/legal")
    def legal(game_id: str, seat: str):
        return repo.get(game_id).legal_orders(seat)

    @app.post(f"{P}/games/{{game_id}}/seats/{{seat}}/check")
    def check(game_id: str, seat: str, body: Orders):
        return _check_json(repo.get(game_id).check(seat, body.orders))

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
        return {"orders": repo.get(game_id).submitted(seat)}

    @app.post(f"{P}/games/{{game_id}}/adjudicate")
    def adjudicate(game_id: str):
        with repo.editing(game_id) as engine:
            result = engine.adjudicate()
        return asdict(result)

    @app.get(f"{P}/games/{{game_id}}/acts")
    def acts(game_id: str):
        return [asdict(a) for a in repo.get(game_id).acts()]

    @app.get(f"{P}/games/{{game_id}}/seats/{{seat}}/ambition")
    def ambition(game_id: str, seat: str):
        status = repo.get(game_id).ambition(seat)
        return asdict(status) if status else None

    @app.post(f"{P}/games/{{game_id}}/fork", status_code=201)
    def fork(game_id: str, body: Fork):
        return {"game_id": repo.add(repo.get(game_id).fork(body.phase))}

    @app.post(f"{P}/games/{{game_id}}/judge")
    def judge(game_id: str, body: Judge):
        return {"verdicts": repo.get(game_id).judge(body.phase, body.commitments)}

    @app.post(f"{P}/games/{{game_id}}/simulate")
    def simulate(game_id: str, body: Simulate):
        try:
            return asdict(repo.get(game_id).simulate(body.orders))
        except SimulationRefused as refused:
            return JSONResponse({seat: _check_json(c) for seat, c in refused.checks.items()}, status_code=422)

    @app.get(f"{P}/maps/{{map_name}}")
    def describe_map(map_name: str):
        return repo.describe_map(map_name)

    return app
