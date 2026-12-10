"""Stores whole engine games as JSON in SQLite. Write-through: every change is on disk before the call returns.

One engine process per database file: the per-game locks that serialise edits live in this process.
"""
import json
import sqlite3
import threading
import uuid
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

from engine.domain.ports import AdjudicatorFactory
from engine.rules_engine import RulesEngine


class SqliteGameRepository:
    def __init__(self, path: Path, factory: AdjudicatorFactory):
        self._factory = factory
        self._lock = threading.Lock()
        self._game_locks: defaultdict[str, threading.RLock] = defaultdict(threading.RLock)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")       # a crash may lose the last writes, never corrupt the file
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        self._db.commit()

    def create(self, map_name: str, seats: list[dict], public_briefing: str) -> tuple[str, RulesEngine]:
        engine = RulesEngine.create(self._factory, map_name, seats, public_briefing)
        return self.add(engine), engine

    def add(self, engine: RulesEngine) -> str:
        game_id = uuid.uuid4().hex[:12]
        self.save(game_id, engine)
        return game_id

    def get(self, game_id: str) -> RulesEngine:
        with self._lock:
            row = self._db.execute("SELECT state FROM games WHERE id = ?", (game_id,)).fetchone()
        if row is None:
            raise KeyError(game_id)
        return RulesEngine.from_dict(self._factory, json.loads(row[0]))

    def save(self, game_id: str, engine: RulesEngine) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO games (id, state) VALUES (?, ?)", (game_id, json.dumps(engine.to_dict())))
            self._db.commit()

    @contextmanager
    def editing(self, game_id: str):
        """Load, change and save one game with no other edit of it in between."""
        with self._lock:
            game_lock = self._game_locks[game_id]
        with game_lock:
            engine = self.get(game_id)
            yield engine
            self.save(game_id, engine)

    def describe_map(self, map_name: str) -> dict:
        return self._factory.new_game(map_name).describe_map()
