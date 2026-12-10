"""The API service's own storage: games (clock, rules, seats), keys, messages, notes, events, results, call log.

The engine keeps the board; this store keeps everything about the conversation and the clock around it.
"""
import json
import sqlite3
import threading

_SCHEMA = """
CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS keys (hash TEXT PRIMARY KEY, game_id TEXT, role TEXT, seat TEXT);
CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT, phase TEXT, round INTEGER,
    sender TEXT, recipients TEXT, text TEXT, reply_to TEXT, sent_at TEXT);
CREATE TABLE IF NOT EXISTS reads (game_id TEXT, seat TEXT, last_id INTEGER, PRIMARY KEY (game_id, seat));
CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT, seat TEXT, phase TEXT,
    kind TEXT, text TEXT, written_at TEXT);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT, seat TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS results (game_id TEXT, phase TEXT, data TEXT, PRIMARY KEY (game_id, phase));
CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS commitments (id INTEGER PRIMARY KEY AUTOINCREMENT, game_id TEXT, data TEXT);
"""


class SqliteStore:
    def __init__(self, path: str):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")       # a crash may lose the last writes, never corrupt the file
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(_SCHEMA)
        if "content" not in {row[1] for row in self._db.execute("PRAGMA table_info(messages)")}:
            self._db.execute("ALTER TABLE messages ADD COLUMN content TEXT")      # databases made before ADR-002
            self._db.commit()

    def _run(self, sql: str, args=()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql: str, args=()) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # games
    def put_game(self, game_id: str, data: dict) -> None:
        self._run("INSERT OR REPLACE INTO games (id, data) VALUES (?, ?)", (game_id, json.dumps(data)))

    def get_game(self, game_id: str) -> dict | None:
        rows = self._all("SELECT data FROM games WHERE id = ?", (game_id,))
        return json.loads(rows[0][0]) if rows else None

    def running_games(self) -> list[str]:
        return [gid for gid, data in self._all("SELECT id, data FROM games") if json.loads(data)["status"] == "running"]

    # keys
    def add_key(self, key_hash: str, game_id: str, role: str, seat: str | None) -> None:
        self._run("INSERT INTO keys VALUES (?, ?, ?, ?)", (key_hash, game_id, role, seat))

    def find_key(self, key_hash: str) -> tuple[str, str, str | None] | None:
        rows = self._all("SELECT game_id, role, seat FROM keys WHERE hash = ?", (key_hash,))
        return rows[0] if rows else None

    # messages
    def add_message(self, game_id, phase, round, sender, recipients, text, reply_to, sent_at, content=None) -> int:
        cur = self._run("INSERT INTO messages (game_id, phase, round, sender, recipients, text, reply_to, sent_at, content) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (game_id, phase, round, sender, json.dumps(recipients), text, reply_to,
                                                               sent_at, json.dumps(content) if content is not None else None))
        return cur.lastrowid

    def messages(self, game_id: str) -> list[dict]:
        cols = ("id", "phase", "round", "sender", "to", "text", "reply_to", "sent_at", "content")
        rows = self._all("SELECT id, phase, round, sender, recipients, text, reply_to, sent_at, content FROM messages "
                         "WHERE game_id = ? ORDER BY id", (game_id,))
        return [dict(zip(cols, r)) | {"to": json.loads(r[4]), "content": json.loads(r[8]) if r[8] else None} for r in rows]

    def mark_read(self, game_id: str, seat: str, last_id: int) -> None:
        self._run("INSERT OR REPLACE INTO reads VALUES (?, ?, ?)", (game_id, seat, last_id))

    def last_read(self, game_id: str, seat: str) -> int:
        rows = self._all("SELECT last_id FROM reads WHERE game_id = ? AND seat = ?", (game_id, seat))
        return rows[0][0] if rows else 0

    # notes
    def add_note(self, game_id, seat, phase, kind, text, written_at) -> int:
        return self._run("INSERT INTO notes (game_id, seat, phase, kind, text, written_at) VALUES (?, ?, ?, ?, ?, ?)",
                         (game_id, seat, phase, kind, text, written_at)).lastrowid

    def notes(self, game_id: str, seat: str | None) -> list[dict]:
        cols = ("id", "seat", "phase", "kind", "text", "written_at")
        sql, args = "SELECT id, seat, phase, kind, text, written_at FROM notes WHERE game_id = ?", [game_id]
        if seat:
            sql, args = sql + " AND seat = ?", args + [seat]
        return [dict(zip(cols, r)) for r in self._all(sql + " ORDER BY id", args)]

    # events: seat None = for every seat
    def add_event(self, game_id: str, seat: str | None, data: dict) -> int:
        return self._run("INSERT INTO events (game_id, seat, data) VALUES (?, ?, ?)", (game_id, seat, json.dumps(data))).lastrowid

    def events(self, game_id: str, seat: str | None, after: int) -> list[dict]:
        sql, args = "SELECT id, data FROM events WHERE game_id = ? AND id > ?", [game_id, after]
        if seat:
            sql, args = sql + " AND (seat IS NULL OR seat = ?)", args + [seat]
        return [json.loads(d) | {"id": str(i)} for i, d in self._all(sql + " ORDER BY id", args)]

    # results
    def put_result(self, game_id: str, phase: str, data: dict) -> None:
        self._run("INSERT OR REPLACE INTO results VALUES (?, ?, ?)", (game_id, phase, json.dumps(data)))

    def result(self, game_id: str, phase: str) -> dict | None:
        rows = self._all("SELECT data FROM results WHERE game_id = ? AND phase = ?", (game_id, phase))
        return json.loads(rows[0][0]) if rows else None

    # commitments
    def add_commitment(self, game_id: str, data: dict) -> str:
        return str(self._run("INSERT INTO commitments (game_id, data) VALUES (?, ?)", (game_id, json.dumps(data))).lastrowid)

    def put_commitment(self, game_id: str, commitment: dict) -> None:
        data = {k: v for k, v in commitment.items() if k != "id"}
        self._run("UPDATE commitments SET data = ? WHERE id = ? AND game_id = ?", (json.dumps(data), int(commitment["id"]), game_id))

    def commitments(self, game_id: str) -> list[dict]:
        return [json.loads(d) | {"id": str(i)} for i, d in self._all("SELECT id, data FROM commitments WHERE game_id = ? ORDER BY id", (game_id,))]

    # call log
    def add_log(self, game_id: str, data: dict) -> None:
        self._run("INSERT INTO log (game_id, data) VALUES (?, ?)", (game_id, json.dumps(data, default=str)))

    def log(self, game_id: str, after: int) -> list[dict]:
        return [json.loads(d) | {"id": str(i)} for i, d in
                self._all("SELECT id, data FROM log WHERE game_id = ? AND id > ? ORDER BY id", (game_id, after))]
