"""A seat played by the court AI: rules and numbers, no model (ADR-002). Same loop shape (step, wait) as the LLM
SeatAgent, so the runners drive either. Speaks to the game only through the GameApi port; the court domain
speaks in seats, and this loop turns the view's powers into seats.

Language (milestone 5) comes through two optional ports: a Voice writes each letter from the court's template, an
Ear reads free-text letters. Without them, or when they fail, the court plays exactly as it does with no model."""
from court.domain.diplomacy import answer, consider_letter, proposals
from court.domain.geography import Geography
from court.domain.ledger import Ledger
from court.domain.letters import for_voice, letter, persona, reply
from court.domain.personality import Personality
from court.domain.strategy import Situation, choose_orders, obligations_from
from court.ports import ApiError, Ear, GameApi, Voice


def _phase_key(phase: str) -> tuple:
    return int(phase[1:5]), "SFW".index(phase[0]), "MRA".index(phase[5])


def _covers(c: dict, phase: str) -> bool:
    return _phase_key(c["from_phase"]) <= _phase_key(phase) <= _phase_key(c["until_phase"])


class CourtSeat:
    def __init__(self, api: GameApi, personality: Personality, start: dict[str, float] | None = None,
                 voice: Voice | None = None, ear: Ear | None = None, voice_to: set[str] | None = None):
        self.api, self.p = api, personality
        self.voice, self.ear = voice, ear
        self.voice_to = voice_to                           # None: every letter; else only letters to these seats
        self.persona, self.places = "", {}
        self.ledger: Ledger | None = None
        self._start = start or {}
        self.geo: Geography | None = None
        self.done: tuple | None = None
        self.seen_result: str | None = None
        self.acts_cursor: str | None = None
        self.events_cursor: str | None = None
        self.failures: list[str] = []
        self.offered: str | None = None                    # seasons: the phase whose offers were made
        self.ordered: tuple | None = None                  # seasons: (phase, deals covering it) the orders were planned for

    # --- the loop ---------------------------------------------------------------------
    def step(self) -> str:
        game, view = self.api.game(), self.api.view()
        me = view["seat"]
        if game["status"] != "running" or next(s for s in game["seats"] if s["seat"] == me)["eliminated"]:
            return "finished"
        if self.ledger is None:
            self.ledger = Ledger(me=me, half_life=self.p.grudge_half_life, start=self._start)
            self.geo = Geography(self.api.map(game["map"]))
            self.persona = persona(view["me"].get("briefing") or "")
            self.places = {pid: d.get("name", pid) for pid, d in self.geo.provinces.items()}
        acted = self._learn(view)
        if game["rules"].get("negotiation_rounds", 2) == 0:
            return "acted" if self._season(game, view) or acted else "waiting"
        key = (view["phase"], view["stage"], view.get("round"))
        if key == self.done or view["me"].get("ready") or view["stage"] not in ("negotiation", "orders"):
            return "acted" if acted else "waiting"
        if view["stage"] == "negotiation":
            self._negotiate(game, view)
        else:
            self._order(game, view)
        self.done = key
        try:
            self.api.ready(view["stage"], view.get("round"))
        except ApiError as e:
            if e.status != 409:
                raise
        return "acted"

    def wait(self, seconds: int) -> None:
        self.events_cursor = self.api.events(self.events_cursor, seconds)["cursor"]

    # --- memory: facts only -----------------------------------------------------------
    def _learn(self, view: dict) -> bool:
        last = view.get("last_result")
        if not last or last == self.seen_result:
            return False
        self.seen_result = last
        self.ledger.decay(1)
        for c in self.api.commitments(phase=last)["commitments"]:
            for v in c["verdicts"]:
                if v["phase"] == last:
                    self.ledger.verdict(by=c["term"]["by"], verdict=v["verdict"])
        acts = self.api.acts(self.acts_cursor)
        self.acts_cursor = acts["cursor"]
        for a in acts["acts"]:
            self.ledger.act(a)
        return True

    # --- duties -----------------------------------------------------------------------
    def _situation(self, game: dict, view: dict, legal: dict) -> Situation:
        seat_of = {s["power"]: s["seat"] for s in game["seats"]}
        board = {seat_of.get(power, power): b for power, b in view["board"].items()}
        return Situation(me=view["seat"], phase=view["phase"], board=board, legal=legal.get("orders", {}),
                         builds_allowed=legal.get("builds_allowed") or 0, power_of={s: p for p, s in seat_of.items()}, geo=self.geo)

    def _send(self, out: dict, me: str, gist: str | None = None) -> None:
        gist = gist or letter(out["content"], me, out["to"], self.p)
        self.api.send(out["to"], self._say(me, out["to"], gist, out.get("content")), out.get("content"), out.get("reply_to"))

    def _say(self, me: str, to: str, gist: str, content: dict | None) -> str:
        if self.voice is None or (self.voice_to is not None and to not in self.voice_to):
            return gist                                    # courts read content, not prose: no model needed
        try:
            return self.voice.write(self.persona, me, to, self.ledger.stance(to), for_voice(gist, content, self.places))
        except Exception as e:                             # the model is optional: the template still says it all
            self.failures.append(f"voice: {e!r}")
            return gist

    # --- seasons (negotiation_rounds 0): one stage per season, mail answered as it comes ---------
    def _season(self, game: dict, view: dict) -> bool:
        """Answer the mail, make this season's offers once, (re)plan orders whenever the deals covering this season
        change, and say ready once the court's own offers are answered or their recipients are ready."""
        if view["stage"] != "orders":
            return False
        me, phase = view["seat"], view["phase"]
        sit = self._situation(game, view, self.api.legal())
        offer = phase.endswith("M") and self.offered != phase
        self.offered = phase
        sent = self._converse(game, sit, self.api.messages()["messages"], propose=offer)
        deals = (phase, tuple(sorted(c["id"] for c in self.api.commitments(phase=phase)["commitments"] if _covers(c, phase))))
        ordered = deals != self.ordered
        if ordered:
            self._order(game, view)
            self.ordered = deals
        if (sent or ordered or not view["me"].get("ready")) and self._settled(me, phase, game):
            if not self.api.view()["me"].get("ready"):
                try:
                    self.api.ready("orders", None)
                    return True
                except ApiError as e:
                    if e.status != 409:
                        raise
        return bool(sent or ordered)

    def _settled(self, me: str, phase: str, game: dict) -> bool:
        """Every offer this court made this season has an answer, or its recipient has said ready (and so will not)."""
        ready = set(self.api.game()["ready"])
        msgs = self.api.messages()["messages"]
        answered = {str(m.get("reply_to")) for m in msgs if (m.get("content") or {}).get("kind") == "answer"}
        return all(str(m["id"]) in answered or set(m["to"]) <= ready for m in msgs
                   if m["sender"] == me and m["phase"] == phase and (m.get("content") or {}).get("kind") == "proposal")

    def _read_free_text(self, game: dict, sit: Situation, msgs: list[dict]) -> int:
        """Free-text letters to this court alone, this phase, not yet replied to: read, decide, reply."""
        me, sent = sit.me, 0
        replied = {str(m["reply_to"]) for m in msgs if m["sender"] == me and m.get("reply_to") is not None}
        seats = [s["seat"] for s in game["seats"]]
        for m in msgs:
            if (m["sender"] == me or m.get("content") or m.get("to") != [me] or m["phase"] != sit.phase
                    or str(m["id"]) in replied):
                continue
            try:
                read = self.ear.read(m["text"], m["sender"], me, seats, self.places, sit.phase)
            except Exception as e:                         # unreadable is answered as read without terms: no retry loop
                self.failures.append(f"ear: {e!r}")
                read = None
            out = consider_letter(read, m, sit, self.p, self.ledger)
            self._send(out, me, reply(out["say"], out["content"], me, out["to"], self.p))
            sent += 1
        return sent

    def _negotiate(self, game: dict, view: dict) -> None:
        sit = self._situation(game, view, self.api.legal())
        self._converse(game, sit, self.api.messages()["messages"], propose=view.get("round") == 1)

    def _converse(self, game: dict, sit: Situation, msgs: list[dict], propose: bool) -> int:
        """Read free text, answer open offers, and (when `propose`) make this phase's offers. Returns letters sent."""
        me, phase, sent = sit.me, sit.phase, 0
        if self.ear is not None:
            sent += self._read_free_text(game, sit, msgs)
            msgs = self.api.messages()["messages"] if sent else msgs
        answered = {str(m.get("reply_to")) for m in msgs if m["sender"] == me and (m.get("content") or {}).get("kind") == "answer"}
        for m in msgs:
            c = m.get("content") or {}
            if (c.get("kind") == "proposal" and m["sender"] != me and str(m["id"]) not in answered
                    and _phase_key(c.get("until") or c.get("phase") or m["phase"]) >= _phase_key(phase)):
                self._send(answer(m, sit, self.p, self.ledger), me)
                sent += 1
        if propose:
            bound = {p for c in self.api.commitments(phase=phase)["commitments"]
                     if c["term"]["type"] == "non_aggression" and _covers(c, phase) for p in c["parties"]} - {me}
            asked = {m["to"][0] for m in msgs if m["sender"] == me and m["phase"] == phase
                     and (m.get("content") or {}).get("kind") == "proposal"}
            for out in proposals(sit, self.p, self.ledger, bound | asked):
                self._send(out, me)
                sent += 1
        return sent

    def _order(self, game: dict, view: dict) -> None:
        legal = self.api.legal()
        if not legal["orders"] and not legal.get("builds_allowed"):
            return
        sit = self._situation(game, view, legal)
        terms = [c["term"] for c in self.api.commitments(phase=view["phase"])["commitments"] if _covers(c, view["phase"])]
        orders = choose_orders(sit, self.p, self.ledger, obligations_from(terms, sit))
        ok, check = self.api.submit(orders)
        if not ok:                                         # should not happen: keep what the engine accepts
            self.failures.append(f"{view['phase']}: refused {check}")
            kept = [v["order"] for v in check.get("check", check).get("verdicts", []) if v.get("valid")]
            if kept:
                self.api.submit(kept)
