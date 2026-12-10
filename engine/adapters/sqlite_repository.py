"""Stores whole engine games as JSON in SQLite. Write-through: every change is on disk before the call returns.

One engine process per database file: the per-game locks, and the games kept loaded between calls, live in
this process. Reads and edits of one game take its lock, so a read never sees an edit half done.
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
        self._loaded: dict[str, RulesEngine] = {}
        self._images: dict[str, dict] = {}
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
        """A private copy, loaded from disk: changing it changes nothing stored."""
        with self._lock:
            row = self._db.execute("SELECT state FROM games WHERE id = ?", (game_id,)).fetchone()
        if row is None:
            raise KeyError(game_id)
        return RulesEngine.from_dict(self._factory, json.loads(row[0]))

    def save(self, game_id: str, engine: RulesEngine) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO games (id, state) VALUES (?, ?)", (game_id, json.dumps(engine.to_dict())))
            self._db.commit()
            self._loaded[game_id] = engine

    def _game_lock(self, game_id: str) -> threading.RLock:
        with self._lock:
            return self._game_locks[game_id]

    def _engine(self, game_id: str) -> RulesEngine:
        if game_id not in self._loaded:
            self._loaded[game_id] = self.get(game_id)
        return self._loaded[game_id]

    @contextmanager
    def reading(self, game_id: str):
        """The loaded game, with no edit of it under way. Do not change it."""
        with self._game_lock(game_id):
            yield self._engine(game_id)

    @contextmanager
    def editing(self, game_id: str):
        """Change and save one game with no other read or edit of it in between. A failed edit is forgotten."""
        with self._game_lock(game_id):
            engine = self._engine(game_id)
            try:
                yield engine
            except BaseException:
                self._loaded.pop(game_id, None)          # half-changed: reload from disk next time
                raise
            self.save(game_id, engine)

    def describe_map(self, map_name: str) -> dict:
        return self._factory.new_game(map_name).describe_map()

    def map_image(self, map_name: str) -> dict:
        with self._lock:
            if map_name not in self._images:                 # read once: it never changes
                self._images[map_name] = self._factory.new_game(map_name).map_image()
            return self._images[map_name]
