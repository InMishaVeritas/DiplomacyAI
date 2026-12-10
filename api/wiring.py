"""Composition root of the API service."""
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi.staticfiles import StaticFiles

from api.adapters.http_engine import HttpEngineClient
from api.adapters.sqlite_store import SqliteStore
from api.service import GameService
from api.web import create_app


def make_api_app(engine_client: httpx.Client, db_path: str, admin_key: str, tick_seconds: float = 1.0,
                 client_dir: Path | None = None):
    """client_dir: a static web client to serve at /play/ (it talks to /v1 like any other client)."""
    service = GameService(engine=HttpEngineClient(engine_client), store=SqliteStore(db_path),
                          now=lambda: datetime.now(timezone.utc).replace(tzinfo=None), admin_key=admin_key)
    app = create_app(service, tick_seconds=tick_seconds)
    if client_dir:
        app.mount("/play", StaticFiles(directory=client_dir, html=True), name="client")
    return app
