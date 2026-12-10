"""The API service: the single entry point to a game (docs/adr-001-architecture.md).

Owns rights, the clock of each phase, messages, sealed notes, events, results and the call log. Knows no
Diplomacy rule: everything about the board comes from the engine, through the EngineClient port.
"""
import hashlib
import secrets
import threading
import uuid
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from typing import Callable

from api.domain import diplomacy, stages
from api.domain.rights import Forbidden, Principal, read_seat, require_admin, require_observer, write_seat
from api.domain.stages import AlreadyReady, PhaseClock, Rules, WrongStage
from api.ports import EngineClient, EngineNotFound, EngineRefused

__all__ = ["GameService", "NotFound", "InvalidRequest", "GameFinished", "OrdersRefused", "WrongStage", "AlreadyReady", "Forbidden"]

NOTE_KINDS = {"diary", "intent", "reasoning", "other"}
MAX_STEPS = 50          # safety net for automatic progress within one call


class NotFound(LookupError):
    pass


class InvalidRequest(ValueError):
    pass


class GameFinished(RuntimeError):
    pass


class OrdersRefused(ValueError):
    def __init__(self, check: dict):
        super().__init__("order set refused")
        self.check = check


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _iso(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


def _clock_to_dict(c: PhaseClock) -> dict:
    return asdict(c) | {"ready": sorted(c.ready), "deadline": _iso(c.deadline)}


def _same_phase(clock: PhaseClock, phase: str | None) -> None:
    """A write that names its phase is refused once that phase is over (the seat planned on a stale view)."""
    if phase is not None and phase != clock.phase:
        raise WrongStage(f"This was meant for {phase}; the game is now in {clock.phase}")


def _clock_from_dict(d: dict) -> PhaseClock:
    return PhaseClock(**(d | {"ready": frozenset(d["ready"]),
                              "deadline": datetime.fromisoformat(d["deadline"]) if d["deadline"] else None}))


class GameService:
    def __init__(self, engine: EngineClient, store, now: Callable[[], datetime], admin_key: str | None = None,
                 warning_window_seconds: int = 30):
        self.engine = engine
        self.store = store
        self.now = now
        self._admin_hash = _hash(admin_key) if admin_key else None
        self.warning_window = warning_window_seconds
        self._locks_guard = threading.Lock()
        self._locks: defaultdict[str, threading.RLock] = defaultdict(threading.RLock)

    def _lock(self, game_id: str) -> threading.RLock:
        """Changes to one game happen one at a time (read the record, change it, write it back)."""
        with self._locks_guard:
            return self._locks[game_id]

    # --- keys ---------------------------------------------------------------------------
    def authenticate(self, key: str) -> Principal:
        h = _hash(key or "")
        if self._admin_hash and secrets.compare_digest(h, self._admin_hash):
            return Principal(role="admin")
        found = self.store.find_key(h)
        if not found:
            raise Forbidden("Unknown key")
        game_id, role, seat = found
        return Principal(role=role, game_id=game_id, seat=seat)

    def _issue_keys(self, game_id: str, seats: list[str]) -> dict:
        seat_keys = {}
        for seat in seats:
            seat_keys[seat] = secrets.token_urlsafe(24)
            self.store.add_key(_hash(seat_keys[seat]), game_id, "seat", seat)
        observer = secrets.token_urlsafe(24)
        self.store.add_key(_hash(observer), game_id, "observer", None)
        return {"game_id": game_id, "seat_keys": seat_keys, "observer_key": observer}

    # --- games ------------------------------------------------------------------------------
    def create_game(self, p: Principal, body: dict) -> dict:
        require_admin(p)
        seats = body.get("seats") or []
        names = [s.get("seat") for s in seats]
        if not seats or len(set(names)) != len(names) or "ALL" in names:
            raise InvalidRequest("seats must be a non-empty list of distinct seat names (ALL is reserved)")
        try:
            engine_id = self.engine.create_game(body.get("map", "standard"), seats, body.get("public_briefing", ""))
        except EngineRefused as e:
            raise InvalidRequest(str(e)) from e
        return self._open_game(engine_id, body, forked_from=None)

    def _open_game(self, engine_id: str, body: dict, forked_from: dict | None) -> dict:
        game_id = uuid.uuid4().hex[:12]
        rules = body.get("rules") or {}
        record = {"engine_id": engine_id, "label": body.get("label", ""), "map": body.get("map", "standard"),
                  "rules": {"max_year": rules.get("max_year"), "negotiation_rounds": rules.get("negotiation_rounds", 2),
                            "deadlines": {"negotiation_round": (rules.get("deadlines") or {}).get("negotiation_round", 0),
                                          "orders": (rules.get("deadlines") or {}).get("orders", 0)},
                            "victory_centres": rules.get("victory_centres", 18)},
                  "seats": body["seats"], "status": "running", "last_result": None, "forked_from": forked_from}
        status = self.engine.status(engine_id)
        record["clock"] = _clock_to_dict(stages.open_phase(status["phase"], self._rules(record), self.now()))
        self.store.put_game(game_id, record)
        self._event(game_id, None, "phase_started", record)
        keys = self._issue_keys(game_id, [s["seat"] for s in body["seats"]])
        self._progress(game_id)
        return keys

    def fork(self, p: Principal, game_id: str, body: dict) -> dict:
        require_admin(p)
        g = self._game(game_id)
        try:
            engine_id = self.engine.fork(g["engine_id"], body["from_phase"])
        except EngineNotFound as e:
            raise NotFound(f"Phase {body['from_phase']} was not played in this game") from e
        rules = g["rules"] | (body.get("rules") or {})
        return self._open_game(engine_id, {"label": g["label"], "map": g["map"], "rules": rules, "seats": g["seats"]},
                               forked_from={"game_id": game_id, "phase": body["from_phase"]})

    def game(self, p: Principal, game_id: str) -> dict:
        read_seat(p, game_id, None)
        g = self._game(game_id)
        c = _clock_from_dict(g["clock"])
        status = self.engine.status(g["engine_id"])
        return {"game_id": game_id, "label": g["label"], "map": g["map"], "status": g["status"], "phase": status["phase"],
                "stage": c.stage, "round": c.round, "deadline": _iso(c.deadline), "ready": sorted(c.ready),
                "seats": [{"seat": s["seat"], "power": s["power"], "eliminated": s["eliminated"]} for s in status["seats"]],
                "rules": g["rules"], "forked_from": g["forked_from"]}

    def close_stage(self, p: Principal, game_id: str) -> dict:
        require_admin(p)
        with self._lock(game_id):
            self._running(game_id)
            self._progress(game_id, force=True)
        return self.game(p, game_id)

    def tick(self) -> None:
        for game_id in self.store.running_games():
            with self._lock(game_id):
                self._progress(game_id)

    # --- one seat's view and orders --------------------------------------------------------
    def view(self, p: Principal, game_id: str, seat: str | None) -> dict:
        seat = self._one_seat(p, game_id, seat)
        g = self._game(game_id)
        c = _clock_from_dict(g["clock"])
        v = self._engine(lambda: self.engine.view(g["engine_id"], seat))
        last_read = self.store.last_read(game_id, seat)
        unread = sum(1 for m in self._visible_messages(game_id, seat) if m["sender"] != seat and m["id"] > last_read)
        v["me"]["ready"] = seat in c.ready
        return v | {"stage": c.stage, "round": c.round, "deadline": _iso(c.deadline), "unread_messages": unread,
                    "last_result": g["last_result"]}

    def legal(self, p: Principal, game_id: str, seat: str | None) -> dict:
        seat = self._one_seat(p, game_id, seat)
        g = self._game(game_id)
        view = self._engine(lambda: self.engine.view(g["engine_id"], seat))
        return {"phase": view["phase"], "orders": self.engine.legal(g["engine_id"], seat), "builds_allowed": view["me"]["builds_allowed"]}

    def check(self, p: Principal, game_id: str, orders: list[str]) -> dict:
        seat = write_seat(p, game_id)
        g = self._running(game_id)
        return self.engine.check(g["engine_id"], seat, orders)

    def submit(self, p: Principal, game_id: str, orders: list[str], phase: str | None = None) -> dict:
        seat = write_seat(p, game_id)
        with self._lock(game_id):                  # never between the stage check and an adjudication
            g = self._running(game_id)
            c = _clock_from_dict(g["clock"])
            _same_phase(c, phase)
            if c.stage not in ("negotiation", "orders"):
                raise WrongStage("Orders are closed for this phase")
            stored, check = self.engine.submit(g["engine_id"], seat, orders)
        if not stored:
            raise OrdersRefused(check)
        return check

    def orders(self, p: Principal, game_id: str, seat: str | None) -> dict:
        seat = self._one_seat(p, game_id, seat)
        engine_id = self._game(game_id)["engine_id"]
        submitted = self.engine.submitted(engine_id, seat)
        return self.engine.check(engine_id, seat, submitted) | {"orders": submitted}

    def ready(self, p: Principal, game_id: str, stage: str, round: int | None, phase: str | None = None) -> None:
        seat = write_seat(p, game_id)
        with self._lock(game_id):
            g = self._running(game_id)
            _same_phase(_clock_from_dict(g["clock"]), phase)
            g["clock"] = _clock_to_dict(stages.mark_ready(_clock_from_dict(g["clock"]), seat, stage, round))
            self.store.put_game(game_id, g)
            self._event(game_id, None, "seat_ready", g, seat=seat)       # wakes seats waiting on this one
            self._progress(game_id)

    # --- messages and notes ---------------------------------------------------------------
    def send_message(self, p: Principal, game_id: str, body: dict) -> dict:
        sender = write_seat(p, game_id)
        with self._lock(game_id):                  # stamped with the stage it was really sent in
            return self._send_message(game_id, sender, body)

    def _send_message(self, game_id: str, sender: str, body: dict) -> dict:
        g = self._running(game_id)
        c = _clock_from_dict(g["clock"])
        seasonal = g["rules"]["negotiation_rounds"] == 0           # one stage per season: talk while ordering
        if c.stage != "negotiation" and not (seasonal and c.stage == "orders"):
            raise WrongStage("Messages can only be sent during negotiation")
        to = body.get("to")
        recipients = [to] if isinstance(to, str) else list(to or [])
        seats = [s["seat"] for s in g["seats"]]
        if recipients != ["ALL"] and (not recipients or any(r not in seats or r == sender for r in recipients)):
            raise InvalidRequest("Recipients must be other seats of this game, or ALL")
        text, content = body.get("text") or "", body.get("content")
        if (not text and not content) or len(text) > 4000:
            raise InvalidRequest("A message needs text (at most 4000 characters), structured content, or both")
        proposal = None
        if content is not None:
            try:
                diplomacy.validate(content, sender, recipients, seats, c.phase)
            except diplomacy.Invalid as e:
                raise InvalidRequest(str(e)) from e
            if content["kind"] == "answer":
                proposal = self._answerable(game_id, sender, body.get("reply_to"), c.phase)
        sent_at = _iso(self.now())
        msg_id = self.store.add_message(game_id, c.phase, c.round, sender, recipients, text, body.get("reply_to"), sent_at, content)
        for r in (seats if recipients == ["ALL"] else recipients):
            if r != sender:
                self._event(game_id, r, "message_received", g, message_id=str(msg_id))
        if proposal and content["answer"] == "accept":
            for made in diplomacy.commitments_from(proposal["content"], proposal["phase"], proposal["sender"], sender):
                cid = self.store.add_commitment(game_id, made | {"proposal": str(proposal["id"]), "accepted_by": sender, "verdicts": []})
                for party in made["parties"]:
                    self._event(game_id, party, "commitment_made", g, commitment_id=cid)
            if seasonal:                           # their orders may predate the deal: reopen them (rounds order after talks)
                g["clock"] = _clock_to_dict(stages.unready(c, {proposal["sender"], sender}))
                self.store.put_game(game_id, g)
        return self._message_out({"id": msg_id, "phase": c.phase, "round": c.round, "sender": sender, "to": recipients,
                                  "text": text, "content": content, "reply_to": body.get("reply_to"), "sent_at": sent_at})

    def _answerable(self, game_id: str, seat: str, reply_to, current_phase: str) -> dict:
        """The proposal this seat may answer, or why not."""
        msgs = self.store.messages(game_id)
        proposal = next((m for m in msgs if str(m["id"]) == str(reply_to)), None)
        if not proposal or not proposal.get("content") or proposal["content"]["kind"] != "proposal":
            raise InvalidRequest("An answer must reply to a proposal (reply_to)")
        if proposal["sender"] == seat:
            raise InvalidRequest("You cannot answer your own proposal")
        if proposal["to"] != ["ALL"] and seat not in proposal["to"]:
            raise InvalidRequest("This proposal was not sent to you")
        last = proposal["content"].get("until") or proposal["content"].get("phase") or proposal["phase"]
        if diplomacy.phase_key(last) < diplomacy.phase_key(current_phase):
            raise InvalidRequest(f"This proposal expired after {last}")
        if any(m["sender"] == seat and str(m.get("reply_to")) == str(proposal["id"]) and (m.get("content") or {}).get("kind") == "answer"
               for m in msgs):
            raise InvalidRequest("You have already answered this proposal")
        return proposal

    def commitments(self, p: Principal, game_id: str, seat: str | None, filters: dict) -> dict:
        seat = read_seat(p, game_id, seat)
        self._game(game_id)
        out = [c for c in self.store.commitments(game_id) if seat is None or seat in c["parties"]]
        if filters.get("phase"):
            out = [c for c in out if diplomacy.covers(c["from_phase"], c["until_phase"], filters["phase"])]
        return {"commitments": out}

    def simulate(self, p: Principal, game_id: str, orders: dict) -> dict:
        read_seat(p, game_id, None)
        g = self._running(game_id)
        ok, body = self.engine.simulate(g["engine_id"], orders)
        if not ok:
            raise OrdersRefused(body)
        return body

    def messages(self, p: Principal, game_id: str, seat: str | None, filters: dict) -> dict:
        seat = read_seat(p, game_id, seat)
        self._game(game_id)
        msgs = self._visible_messages(game_id, seat) if seat else self.store.messages(game_id)
        if filters.get("phase"):
            msgs = [m for m in msgs if m["phase"] == filters["phase"]]
        other = filters.get("with")
        if other:
            msgs = [m for m in msgs if (m["sender"] == seat and other in m["to"]) or m["sender"] == other]
        after = int(filters.get("after") or 0)
        msgs = [m for m in msgs if m["id"] > after]
        if p.role == "seat" and msgs:
            self.store.mark_read(game_id, seat, max(self.store.last_read(game_id, seat), msgs[-1]["id"]))
        return {"messages": [self._message_out(m) for m in msgs], "cursor": str(msgs[-1]["id"]) if msgs else str(after)}

    def write_note(self, p: Principal, game_id: str, body: dict) -> dict:
        seat = write_seat(p, game_id)
        g = self._game(game_id)
        if body.get("kind") not in NOTE_KINDS or not body.get("text"):
            raise InvalidRequest(f"kind must be one of {sorted(NOTE_KINDS)} and text non-empty")
        phase = _clock_from_dict(g["clock"]).phase
        written_at = _iso(self.now())
        note_id = self.store.add_note(game_id, seat, phase, body["kind"], body["text"], written_at)
        return {"id": str(note_id), "seat": seat, "phase": phase, "kind": body["kind"], "text": body["text"], "written_at": written_at}

    def notes(self, p: Principal, game_id: str, seat: str | None) -> dict:
        g = self._game(game_id)
        if p.role == "seat" and g["status"] == "finished" and p.game_id == game_id:
            target = seat                                      # the reveal: every journal is open at the end
        else:
            target = read_seat(p, game_id, seat)
        return {"notes": [n | {"id": str(n["id"])} for n in self.store.notes(game_id, target)]}

    # --- shared reading ----------------------------------------------------------------------
    def phases(self, p: Principal, game_id: str) -> list[str]:
        read_seat(p, game_id, None)
        return self.engine.phases(self._game(game_id)["engine_id"])

    def result(self, p: Principal, game_id: str, phase: str) -> dict:
        read_seat(p, game_id, None)
        r = self.store.result(game_id, phase)
        if r is None:
            raise NotFound(f"No result for {phase}")
        return r

    def acts(self, p: Principal, game_id: str, filters: dict) -> dict:
        read_seat(p, game_id, None)
        acts = [{k: v for k, v in a.items() if v is not None} for a in self.engine.acts(self._game(game_id)["engine_id"])]
        after = int(filters.get("after") or 0)
        acts = acts[after:]
        if filters.get("by"):
            acts = [a for a in acts if a.get("by") == filters["by"]]
        if filters.get("against"):
            acts = [a for a in acts if a.get("against") == filters["against"]]
        return {"acts": acts, "cursor": str(after + len(acts))}

    def ambitions(self, p: Principal, game_id: str, seat: str | None) -> list[dict]:
        wanted = read_seat(p, game_id, seat)
        g = self._game(game_id)
        out = []
        for s in g["seats"]:
            if s.get("ambition") and wanted in (None, s["seat"]):
                status = self.engine.ambition(g["engine_id"], s["seat"]) or {"grades": {}}
                grades = [{"year": int(y), "grade": gr} for y, gr in sorted(status["grades"].items(), key=lambda kv: int(kv[0]))]
                out.append({"seat": s["seat"], "ambition": s["ambition"], "grades": grades})
        return out

    def events(self, p: Principal, game_id: str, after: str | None = None) -> dict:
        seat = read_seat(p, game_id, None)
        self._game(game_id)
        start = int(after or 0)
        events = self.store.events(game_id, seat, start)
        return {"events": events, "cursor": events[-1]["id"] if events else str(start)}

    def log(self, p: Principal, game_id: str, after: str | None = None) -> dict:
        require_observer(p, game_id)
        entries = self.store.log(game_id, int(after or 0))
        return {"entries": entries, "cursor": entries[-1]["id"] if entries else str(after or 0)}

    def record_call(self, game_id: str, p: Principal | None, method: str, path: str, request, status: int, response) -> None:
        if self.store.get_game(game_id) is None:
            return
        self.store.add_log(game_id, {"at": _iso(self.now()), "role": p.role if p else None, "seat": p.seat if p else None,
                                     "method": method, "path": path, "request": request, "status": status,
                                     "response": response})

    def describe_map(self, map_name: str) -> dict:
        return self._engine(lambda: self.engine.describe_map(map_name))

    def map_image(self, map_name: str) -> dict:
        return self._engine(lambda: self.engine.map_image(map_name))

    # --- the clock ------------------------------------------------------------------------------
    def _progress(self, game_id: str, force: bool = False) -> None:
        for _ in range(MAX_STEPS):
            g = self._game(game_id)
            if g["status"] != "running":
                return
            c = _clock_from_dict(g["clock"])
            now = self.now()
            if not force and not stages.is_due(c, self._expected(g, c), now):
                if stages.needs_warning(c, now, self.warning_window):
                    g["clock"] = _clock_to_dict(c.warned())
                    self.store.put_game(game_id, g)
                    self._event(game_id, None, "deadline_soon", g)
                return
            force = False
            c, step = stages.advance(c, self._rules(g), now)
            g["clock"] = _clock_to_dict(c)
            if step == "round_started":
                self.store.put_game(game_id, g)
                self._event(game_id, None, "round_started", g)
            elif step == "orders_started":
                self.store.put_game(game_id, g)
                self._event(game_id, None, "stage_changed", g)
            else:
                self._adjudicate(game_id, g)

    def _adjudicate(self, game_id: str, g: dict) -> None:
        result = self.engine.adjudicate(g["engine_id"])
        phase = result["phase"]
        self.store.put_result(game_id, phase, result)
        g["last_result"] = phase
        self.store.put_game(game_id, g)
        self._event(game_id, None, "phase_resolved", g, phase=phase)
        self._judge(game_id, g, phase)
        status = self.engine.status(g["engine_id"])
        if self._finished(g, status):
            g["status"] = "finished"
            self.store.put_game(game_id, g)
            self._event(game_id, None, "game_finished", g, phase=phase)
            return
        g["clock"] = _clock_to_dict(stages.open_phase(status["phase"], self._rules(g), self.now()))
        self.store.put_game(game_id, g)
        self._event(game_id, None, "phase_started", g)

    def _judge(self, game_id: str, g: dict, phase: str) -> None:
        """Ask the engine whether the commitments covering a movement phase were kept; tell both parties."""
        if not phase.endswith("M"):
            return
        due = [c for c in self.store.commitments(game_id)
               if c["term"]["type"] not in diplomacy.RECORDED_ONLY and diplomacy.covers(c["from_phase"], c["until_phase"], phase)]
        if not due:
            return
        other = lambda c: next(p for p in c["parties"] if p != c["term"]["by"])
        verdicts = self.engine.judge(g["engine_id"], phase, [{"id": c["id"], "term": c["term"], "toward": other(c)} for c in due])
        by_id = {v["id"]: v["verdict"] for v in verdicts}
        for c in due:
            c["verdicts"].append({"phase": phase, "verdict": by_id[c["id"]]})
            self.store.put_commitment(game_id, c)
            for party in c["parties"]:
                self._event(game_id, party, "commitment_judged", g, phase=phase, commitment_id=c["id"], verdict=by_id[c["id"]])

    def _finished(self, g: dict, status: dict) -> bool:
        max_year = g["rules"].get("max_year")
        if max_year and int(status["phase"][1:5]) > max_year:
            return True
        return any(len(c) >= g["rules"]["victory_centres"] for c in status["centres"].values())

    def _expected(self, g: dict, c: PhaseClock) -> set[str]:
        status = self.engine.status(g["engine_id"])
        alive = [s for s in status["seats"] if not s["eliminated"]]
        if c.stage == "negotiation":
            return {s["seat"] for s in alive}
        return {s["seat"] for s in alive if s["has_orders"]}

    @staticmethod
    def _rules(g: dict) -> Rules:
        r = g["rules"]
        return Rules(negotiation_rounds=r["negotiation_rounds"], negotiation_round_seconds=r["deadlines"]["negotiation_round"],
                     orders_seconds=r["deadlines"]["orders"])

    # --- helpers --------------------------------------------------------------------------------
    def _game(self, game_id: str) -> dict:
        g = self.store.get_game(game_id)
        if g is None:
            raise NotFound(f"No game {game_id}")
        return g

    def _running(self, game_id: str) -> dict:
        g = self._game(game_id)
        if g["status"] != "running":
            raise GameFinished("The game is over")
        return g

    def _one_seat(self, p: Principal, game_id: str, seat: str | None) -> str:
        seat = read_seat(p, game_id, seat)
        if seat is None:
            raise InvalidRequest("Give ?seat= to read one seat")
        if seat not in [s["seat"] for s in self._game(game_id)["seats"]]:
            raise NotFound(f"No seat {seat}")
        return seat

    def _visible_messages(self, game_id: str, seat: str) -> list[dict]:
        return [m for m in self.store.messages(game_id) if m["sender"] == seat or seat in m["to"] or m["to"] == ["ALL"]]

    @staticmethod
    def _message_out(m: dict) -> dict:
        return m | {"id": str(m["id"])}

    def _event(self, game_id: str, audience: str | None, kind: str, g: dict, **extra) -> None:
        """Record an event for one seat (audience), or for everyone (None)."""
        c = _clock_from_dict(g["clock"])
        data = {"type": kind, "at": _iso(self.now()), "phase": c.phase, "stage": c.stage, "round": c.round,
                "deadline": _iso(c.deadline)} | extra
        self.store.add_event(game_id, audience, {k: v for k, v in data.items() if v is not None})

    def _engine(self, call):
        try:
            return call()
        except EngineNotFound as e:
            raise NotFound(str(e)) from e
