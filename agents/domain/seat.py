"""One seat's agent: the policy that turns what the API says into model calls and API calls.

It holds no game rule. What is legal, what an order does and why one is refused all come from the API;
the model reads those answers through tools.
"""
import json
from dataclasses import dataclass
from typing import Callable

from agents.domain.errors import ApiError, LlmUnavailable
from agents.domain.memory import Diary, Entry
from agents.domain.stance import Stance, parse_reflection
from agents.domain.toolloop import Llm, Tool, ToolFailed, run_tools

NUDGE = ("You have not submitted any orders yet, so your units would stay idle. "
         "Submit them now with submit_orders; a refused set comes back with the reasons.")
_ORDERS = {"type": "object", "properties": {"orders": {"type": "array", "items": {"type": "string"}}}, "required": ["orders"]}


@dataclass(frozen=True)
class Prompts:
    system: str
    negotiation: str
    orders: str
    reflection: str
    compaction: str


@dataclass(frozen=True)
class Settings:
    max_tool_steps: int = 12
    diary_limit: int = 16
    diary_keep: int = 6


class SeatAgent:
    def __init__(self, api, llm: Llm, prompts: Prompts, settings: Settings = Settings(), diary: Diary | None = None,
                 log: Callable[[dict], None] = lambda _: None):
        self.api, self.llm, self.prompts, self.settings = api, llm, prompts, settings
        self.diary = diary or Diary()
        self.stance = Stance()
        self.log = log
        self.done: tuple | None = None
        self.reflected: str | None = None
        self.letters_cursor: str | None = None
        self.events_cursor: str | None = None
        self.failures: list[str] = []

    # --- the loop ---------------------------------------------------------------------
    def step(self) -> str:
        """Do whatever is due now. Returns finished, acted or waiting."""
        game = self.api.game()
        view = self.api.view()
        me = next(s for s in game["seats"] if s["seat"] == view["seat"])
        if game["status"] != "running" or me["eliminated"]:
            return "finished"
        acted = False
        if view.get("last_result") and view["last_result"] != self.reflected:
            self._guarded(view, "reflection", lambda: self._reflect(view))
            self.reflected = view["last_result"]
            acted = True
        key = (view["phase"], view["stage"], view.get("round"))
        if key == self.done or view["me"].get("ready") or view["stage"] not in ("negotiation", "orders"):
            return "acted" if acted else "waiting"
        if view["stage"] == "negotiation":
            self._guarded(view, "negotiation", lambda: self._negotiate(view, game))
        else:
            self._guarded(view, "orders", lambda: self._order(view, game))
        self.done = key
        self._ready(view)
        return "acted"

    def wait(self, seconds: int) -> None:
        answer = self.api.events(self.events_cursor, seconds)
        self.events_cursor = answer["cursor"]

    # --- duties -----------------------------------------------------------------------
    def _negotiate(self, view: dict, game: dict) -> None:
        user = self.prompts.negotiation.format(round=view.get("round"), rounds=game["rules"]["negotiation_rounds"],
                                               **self._context(view))
        tools = [self._send_message_tool(), *self._order_tools()]
        out = self._run(view, "negotiation", user, tools)
        if out.text.strip():
            self._remember(view["phase"], "negotiation", out.text)

    def _order(self, view: dict, game: dict) -> None:
        legal = self.api.legal()
        if not legal["orders"] and not legal.get("builds_allowed"):
            return
        user = self.prompts.orders.format(**self._context(view))
        out = self._run(view, "orders", user, self._order_tools())
        submitted = any(c.name == "submit_orders" and not c.failed for c in out.calls)
        if not submitted and not self.api.orders()["orders"]:
            messages = [*self._messages(view, user), *out.messages, {"role": "assistant", "content": out.text or ""},
                        {"role": "user", "content": NUDGE}]
            out = run_tools(self.llm, messages, self._order_tools(), self.settings.max_tool_steps)
            self.log({"phase": view["phase"], "duty": "orders-nudge", "messages": out.messages, "text": out.text})
        if out.text.strip():
            self._remember(view["phase"], "intent", out.text)

    def _reflect(self, view: dict) -> None:
        phase = view["last_result"]
        result = self.api.result(phase)
        user = self.prompts.reflection.format(phase=phase, result=json.dumps(result, indent=1), diary=self._memory())
        out = self._run(view, "reflection", user, [])
        entry, self.stance = parse_reflection(out.text, self.stance)
        self.log({"phase": phase, "duty": "stance", **self.stance.to_dict()})
        if entry:
            self._remember(phase, "reflection", entry)

    # --- tools offered to the model ----------------------------------------------------
    def _order_tools(self) -> list[Tool]:
        def submit(args):
            ok, check = self.api.submit(list(args.get("orders") or []))
            if not ok:
                raise ToolFailed({"refused": "nothing was stored", "check": check})
            return {"stored": True, "check": check}
        return [Tool("list_legal_orders", "Every order each of your units may be given now (and how many builds you are owed).",
                     {"type": "object", "properties": {}}, lambda _: self._api(self.api.legal)),
                Tool("check_orders", "Check a set of orders without storing it: each order comes back valid, or with "
                     "the reason it is refused and close alternatives.", _ORDERS, lambda a: self._api(self.api.check, list(a.get("orders") or []))),
                Tool("submit_orders", "Store your full set of orders for this phase, replacing any earlier set. "
                     "All or nothing: if one order is refused, nothing is stored and the reasons come back.", _ORDERS, submit)]

    def _send_message_tool(self) -> Tool:
        return Tool("send_message", "Send a private letter to one ruler, several, or ALL. Others will not see it.",
                    {"type": "object", "properties": {"to": {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}],
                                                             "description": "A seat name, a list of them, or ALL"},
                                                      "text": {"type": "string"}}, "required": ["to", "text"]},
                    lambda a: self._api(self.api.send_message, a.get("to"), a.get("text", "")))

    @staticmethod
    def _api(fn, *args):
        try:
            return fn(*args)
        except ApiError as e:
            raise ToolFailed(e.body) from e

    # --- helpers --------------------------------------------------------------------------
    def _run(self, view: dict, duty: str, user: str, tools: list[Tool]):
        messages = self._messages(view, user)
        out = run_tools(self.llm, messages, tools, self.settings.max_tool_steps if tools else 1)
        self.log({"phase": view["phase"], "stage": view["stage"], "round": view.get("round"), "duty": duty,
                  "prompt": user, "messages": out.messages, "text": out.text, "stopped": out.stopped})
        return out

    def _messages(self, view: dict, user: str) -> list[dict]:
        system = self.prompts.system.format(seat=view["seat"], power=view["me"].get("power", ""),
                                            briefing=view["me"].get("briefing", ""), public_briefing=view.get("public_briefing", ""))
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def _context(self, view: dict) -> dict:
        stored = self.api.orders()["orders"]
        return {"situation": situation(view), "diary": self._memory(), "letters": self._new_letters(view["seat"]),
                "orders": ", ".join(stored) if stored else "none"}

    def _memory(self) -> str:
        return self.stance.render() + "\n\n" + (self.diary.render() or "(no diary entries yet)")

    def _new_letters(self, seat: str) -> str:
        answer = self.api.messages(after=self.letters_cursor)
        self.letters_cursor = answer["cursor"]
        lines = [letter_line(m, seat) for m in answer["messages"]]
        return "\n".join(lines) if lines else "(no new letters)"

    def _remember(self, phase: str, kind: str, text: str) -> None:
        entry = self.diary.add(phase, kind, text)
        try:
            self.api.write_note("diary", _entry_line(entry))
        except ApiError as e:
            self.failures.append(f"{phase} note: {e}")
        if self.diary.needs_compaction(self.settings.diary_limit):
            self.diary.compact(self.settings.diary_keep, self._summarize)

    def _summarize(self, previous: str, old: list[Entry]) -> str:
        user = self.prompts.compaction.format(summary=previous or "(none)", entries="\n".join(_entry_line(e) for e in old))
        reply = self.llm.chat([{"role": "user", "content": user}], [])
        return reply.text or previous

    def _guarded(self, view: dict, duty: str, work: Callable[[], None]) -> None:
        try:
            work()
        except LlmUnavailable as e:
            self.failures.append(f"{view['phase']} {duty}: {e}")
            self.log({"phase": view["phase"], "duty": duty, "failure": str(e)})

    def _ready(self, view: dict) -> None:
        try:
            self.api.ready(view["stage"], view.get("round"))
        except ApiError as e:
            if e.status != 409:          # 409: the stage closed meanwhile (deadline) or we were already ready
                raise


def _entry_line(e: Entry) -> str:
    return f"[{e.phase} {e.kind}] {e.text}"


def letter_line(m: dict, seat: str) -> str:
    to = "ALL" if m["to"] == ["ALL"] else ("you" if m["to"] == [seat] else ", ".join(m["to"]))
    sender = "You" if m["sender"] == seat else m["sender"]
    return f"[{m['phase']} round {m.get('round')}] {sender} to {to}: {m['text']}"


def situation(view: dict) -> str:
    """The view as plain text: the same facts the API gave, nothing inferred."""
    me = view["me"]
    head = f"Phase {view['phase']}, {view['stage']}" + (f" round {view['round']}" if view.get("round") else "")
    if view.get("deadline"):
        head += f", deadline {view['deadline']}"
    lines = [head + ".", f"You are {view['seat']} ({me.get('power')}).",
             f"Your units: {', '.join(me.get('units', [])) or 'none'}.",
             f"Your centres: {', '.join(me.get('centres', [])) or 'none'} (home: {', '.join(me.get('home_centres', []))}).",
             "Board:"]
    for power, facts in sorted(view["board"].items()):
        lines.append(f"- {power}: units {', '.join(facts.get('units', [])) or 'none'}; centres {', '.join(facts.get('centres', [])) or 'none'}")
    if me.get("builds_allowed"):
        lines.append(f"Builds allowed this phase: {me['builds_allowed']}.")
    return "\n".join(lines)
