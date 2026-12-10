"""Composition root of the API service."""
from datetime import datetime, timezone

import httpx

from api.adapters.http_engine import HttpEngineClient
from api.adapters.sqlite_store import SqliteStore
from api.service import GameService
from api.web import create_app


def make_api_app(engine_client: httpx.Client, db_path: str, admin_key: str, tick_seconds: float = 1.0):
    service = GameService(engine=HttpEngineClient(engine_client), store=SqliteStore(db_path),
                          now=lambda: datetime.now(timezone.utc).replace(tzinfo=None), admin_key=admin_key)
    return create_app(service, tick_seconds=tick_seconds)
