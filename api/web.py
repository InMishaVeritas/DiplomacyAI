"""HTTP layer of the API service: routes of docs/api/openapi.yaml, keys, problem+json errors, call log, events.

Thin: each route reads the key, calls GameService, and shapes the answer. No game logic here.
"""
import asyncio
import json
import re
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from api.domain.rights import Forbidden, Principal
from api.ports import EngineUnavailable
from api.service import AlreadyReady, GameFinished, GameService, InvalidRequest, NotFound, OrdersRefused, WrongStage

V = "/v1"
_GAME_PATH = re.compile(r"^/v1/games/([^/]+)")
_PROBLEMS = [(Forbidden, 403, "FORBIDDEN_SEAT"), (NotFound, 404, "NOT_FOUND"), (InvalidRequest, 400, "INVALID_REQUEST"),
             (WrongStage, 409, "WRONG_STAGE"), (AlreadyReady, 409, "ALREADY_READY"), (GameFinished, 409, "GAME_FINISHED"),
             (EngineUnavailable, 502, "ENGINE_ERROR")]


class Unauthorized(Exception):
    pass


def problem(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse({"type": "about:blank", "title": code.replace("_", " ").capitalize(), "status": status,
                         "code": code, "detail": detail}, status_code=status, media_type="application/problem+json")


def create_app(service: GameService, tick_seconds: float = 1.0) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_):
        task = asyncio.create_task(_ticker(service, tick_seconds)) if tick_seconds else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title="DiplomacyAI game API", version="1.0.0-draft", lifespan=lifespan)

    for exc, status, code in _PROBLEMS:
        app.add_exception_handler(exc, lambda _r, e, s=status, c=code: problem(s, c, str(e)))
    app.add_exception_handler(Unauthorized, lambda _r, e: problem(401, "UNAUTHORIZED", str(e)))
    app.add_exception_handler(OrdersRefused, lambda _r, e: JSONResponse(e.check, status_code=422))

    def who(request: Request) -> Principal:
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            raise Unauthorized("Bearer key required")
        try:
            return service.authenticate(auth[7:].strip())
        except Forbidden as e:
            raise Unauthorized(str(e)) from e

    @app.middleware("http")
    async def call_log(request: Request, call_next):
        match = _GAME_PATH.match(request.url.path)
        raw = await request.body() if match else b""
        response = await call_next(request)
        if not match or request.url.path.endswith("/events/stream"):
            return response
        chunks = [c async for c in response.body_iterator]
        body = b"".join(chunks)
        try:
            principal = who(request)
        except Unauthorized:
            principal = None
        service.record_call(match.group(1), principal, request.method, request.url.path + (f"?{request.url.query}" if request.url.query else ""),
                            _json_or_text(raw), response.status_code, _json_or_text(body[:4000]))
        return Response(body, status_code=response.status_code, headers=dict(response.headers), media_type=response.media_type)

    # --- maps and games -------------------------------------------------------------------
    @app.get(V + "/maps/{map_id}")
    def get_map(map_id: str, request: Request):
        who(request)
        return service.describe_map(map_id)

    @app.get(V + "/maps/{map_id}/image")
    def get_map_image(map_id: str, request: Request):
        who(request)
        return service.map_image(map_id)

    @app.post(V + "/games", status_code=201)
    def create_game(request: Request, body: dict = Body(...)):
        return service.create_game(who(request), body)

    @app.get(V + "/games/{game_id}")
    def get_game(game_id: str, request: Request):
        return service.game(who(request), game_id)

    @app.post(V + "/games/{game_id}/fork", status_code=201)
    def fork(game_id: str, request: Request, body: dict = Body(...)):
        return service.fork(who(request), game_id, body)

    @app.post(V + "/games/{game_id}/close-stage")
    def close_stage(game_id: str, request: Request):
        return service.close_stage(who(request), game_id)

    # --- one seat ---------------------------------------------------------------------------
    @app.get(V + "/games/{game_id}/view")
    def view(game_id: str, request: Request, seat: str | None = None):
        return service.view(who(request), game_id, seat)

    @app.get(V + "/games/{game_id}/orders/legal")
    def legal(game_id: str, request: Request, seat: str | None = None):
        return service.legal(who(request), game_id, seat)

    @app.post(V + "/games/{game_id}/orders/check")
    def check(game_id: str, request: Request, body: dict = Body(...)):
        return service.check(who(request), game_id, _orders(body))

    @app.get(V + "/games/{game_id}/orders")
    def get_orders(game_id: str, request: Request, seat: str | None = None):
        return service.orders(who(request), game_id, seat)

    @app.put(V + "/games/{game_id}/orders")
    def put_orders(game_id: str, request: Request, body: dict = Body(...)):
        return service.submit(who(request), game_id, _orders(body), body.get("phase"))

    @app.post(V + "/games/{game_id}/ready", status_code=204)
    def ready(game_id: str, request: Request, body: dict = Body(...)):
        if body.get("stage") not in ("negotiation", "orders", "resolved"):
            raise InvalidRequest("stage must be negotiation or orders")
        service.ready(who(request), game_id, body["stage"], body.get("round"), body.get("phase"))
        return Response(status_code=204)

    @app.get(V + "/games/{game_id}/messages")
    def get_messages(game_id: str, request: Request, seat: str | None = None, phase: str | None = None,
                     after: str | None = None):
        filters = {"phase": phase, "with": request.query_params.get("with"), "after": after}
        return service.messages(who(request), game_id, seat, filters)

    @app.post(V + "/games/{game_id}/messages", status_code=201)
    def post_message(game_id: str, request: Request, body: dict = Body(...)):
        return service.send_message(who(request), game_id, body)

    @app.get(V + "/games/{game_id}/commitments")
    def get_commitments(game_id: str, request: Request, seat: str | None = None, phase: str | None = None):
        return service.commitments(who(request), game_id, seat, {"phase": phase})

    @app.post(V + "/games/{game_id}/orders/simulate")
    def simulate(game_id: str, request: Request, body: dict = Body(...)):
        orders = body.get("orders")
        if not isinstance(orders, dict) or not all(isinstance(v, list) and all(isinstance(o, str) for o in v) for v in orders.values()):
            raise InvalidRequest("orders must map seats to lists of orders")
        return service.simulate(who(request), game_id, orders)

    @app.get(V + "/games/{game_id}/notes")
    def get_notes(game_id: str, request: Request, seat: str | None = None):
        return service.notes(who(request), game_id, seat)

    @app.post(V + "/games/{game_id}/notes", status_code=201)
    def post_note(game_id: str, request: Request, body: dict = Body(...)):
        return service.write_note(who(request), game_id, body)

    @app.get(V + "/games/{game_id}/ambitions")
    def ambitions(game_id: str, request: Request, seat: str | None = None):
        return service.ambitions(who(request), game_id, seat)

    # --- shared ----------------------------------------------------------------------------
    @app.get(V + "/games/{game_id}/phases")
    def phases(game_id: str, request: Request):
        return service.phases(who(request), game_id)

    @app.get(V + "/games/{game_id}/phases/{phase}/result")
    def result(game_id: str, phase: str, request: Request):
        return service.result(who(request), game_id, phase)

    @app.get(V + "/games/{game_id}/acts")
    def acts(game_id: str, request: Request, by: str | None = None, against: str | None = None, after: str | None = None):
        return service.acts(who(request), game_id, {"by": by, "against": against, "after": after})

    @app.get(V + "/games/{game_id}/log")
    def log(game_id: str, request: Request, after: str | None = None):
        return service.log(who(request), game_id, after)

    # --- events ----------------------------------------------------------------------------
    @app.get(V + "/games/{game_id}/events")
    async def events(game_id: str, request: Request, after: str | None = None, wait: int = 0):
        principal = who(request)
        deadline = asyncio.get_running_loop().time() + min(max(wait, 0), 60)
        while True:
            answer = service.events(principal, game_id, after)
            if answer["events"] or asyncio.get_running_loop().time() >= deadline:
                return answer
            await asyncio.sleep(0.25)

    @app.get(V + "/games/{game_id}/events/stream")
    async def stream(game_id: str, request: Request, after: str | None = None, limit: int | None = None):
        principal = who(request)
        service.events(principal, game_id, after)            # rights and existence checked before streaming

        async def feed():
            cursor, sent = after, 0
            while not await request.is_disconnected():
                answer = service.events(principal, game_id, cursor)
                for e in answer["events"]:
                    yield f"id: {e['id']}\ndata: {json.dumps(e)}\n\n"
                    sent += 1
                    if limit and sent >= limit:
                        return
                cursor = answer["cursor"]
                await asyncio.sleep(0.5)

        return StreamingResponse(feed(), media_type="text/event-stream")

    return app


def _orders(body: dict) -> list[str]:
    orders = body.get("orders")
    if not isinstance(orders, list) or not all(isinstance(o, str) for o in orders):
        raise InvalidRequest("orders must be a list of strings")
    return orders


def _json_or_text(raw: bytes):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")


async def _ticker(service: GameService, seconds: float) -> None:
    while True:
        await asyncio.sleep(seconds)
        try:
            service.tick()
        except Exception:      # one failing game must not stop the clock of the others
            pass
