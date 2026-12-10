"""A seat played by the court AI: rules and numbers, no model (ADR-002). Same loop shape (step, wait) as the LLM
SeatAgent, so the runners drive either. Speaks to the game only through the GameApi port; the court domain
speaks in seats, and this loop turns the view's powers into seats."""
from court.domain.diplomacy import answer, proposals
from court.domain.geography import Geography
from court.domain.ledger import Ledger
from court.domain.letters import letter
from court.domain.personality import Personality
from court.domain.strategy import Situation, choose_orders, obligations_from
from court.ports import ApiError, GameApi


def _phase_key(phase: str) -> tuple:
    return int(phase[1:5]), "SFW".index(phase[0]), "MRA".index(phase[5])


def _covers(c: dict, phase: str) -> bool:
    return _phase_key(c["from_phase"]) <= _phase_key(phase) <= _phase_key(c["until_phase"])


class CourtSeat:
    def __init__(self, api: GameApi, personality: Personality, start: dict[str, float] | None = None):
        self.api, self.p = api, personality
        self.ledger: Ledger | None = None
        self._start = start or {}
        self.geo: Geography | None = None
        self.done: tuple | None = None
        self.seen_result: str | None = None
        self.acts_cursor: str | None = None
        self.events_cursor: str | None = None
        self.failures: list[str] = []

    # --- the loop ---------------------------------------------------------------------
    def step(self) -> str:
        game, view = self.api.game(), self.api.view()
        me = view["seat"]
        if game["status"] != "running" or next(s for s in game["seats"] if s["seat"] == me)["eliminated"]:
            return "finished"
        if self.ledger is None:
            self.ledger = Ledger(me=me, half_life=self.p.grudge_half_life, start=self._start)
            self.geo = Geography(self.api.map(game["map"]))
        acted = self._learn(view)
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

    def _send(self, out: dict, me: str) -> None:
        self.api.send(out["to"], letter(out["content"], me, out["to"], self.p), out["content"], out.get("reply_to"))

    def _negotiate(self, game: dict, view: dict) -> None:
        me, phase = view["seat"], view["phase"]
        sit = self._situation(game, view, self.api.legal())
        msgs = self.api.messages()["messages"]
        answered = {str(m.get("reply_to")) for m in msgs if m["sender"] == me and (m.get("content") or {}).get("kind") == "answer"}
        for m in msgs:
            c = m.get("content") or {}
            if (c.get("kind") == "proposal" and m["sender"] != me and str(m["id"]) not in answered
                    and _phase_key(c.get("until") or c.get("phase") or m["phase"]) >= _phase_key(phase)):
                self._send(answer(m, sit, self.p, self.ledger), me)
        if view.get("round") == 1:
            bound = {p for c in self.api.commitments(phase=phase)["commitments"]
                     if c["term"]["type"] == "non_aggression" and _covers(c, phase) for p in c["parties"]} - {me}
            asked = {m["to"][0] for m in msgs if m["sender"] == me and m["phase"] == phase
                     and (m.get("content") or {}).get("kind") == "proposal"}
            for out in proposals(sit, self.p, self.ledger, bound | asked):
                self._send(out, me)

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
