"""A game API for one seat, in memory, and a model that follows a script."""
from agents.domain.toolloop import Reply
from agents.ports import ApiError


class FakeGameApi:
    def __init__(self, seat="MILAN", power="ITALY"):
        self.seat, self.power = seat, power
        self.status, self.phase, self.stage, self.round = "running", "S1901M", "negotiation", 1
        self.rounds = 2
        self.me_ready, self.last_result, self.eliminated = False, None, False
        self.legal_orders = {"ROM": ["A ROM H", "A ROM - APU"], "NAP": ["F NAP H", "F NAP - ION"]}
        self.builds_allowed = 0
        self.stored: list[str] = []
        self.inbox: list[dict] = []
        self.sent, self.notes, self.readies, self.submits = [], [], [], []
        self.results = {}
        self.ready_error = None

    def game(self):
        return {"status": self.status, "phase": self.phase, "stage": self.stage, "round": self.round,
                "rules": {"negotiation_rounds": self.rounds, "max_year": 1906},
                "seats": [{"seat": self.seat, "power": self.power, "eliminated": self.eliminated},
                          {"seat": "VIENNA", "power": "AUSTRIA", "eliminated": False}]}

    def view(self):
        return {"seat": self.seat, "phase": self.phase, "stage": self.stage, "round": self.round, "deadline": None,
                "public_briefing": "Italy is Austria's vassal.", "last_result": self.last_result, "unread_messages": 0,
                "me": {"power": self.power, "units": ["A ROM", "F NAP"], "centres": ["ROM", "NAP"], "home_centres": ["ROM", "NAP"],
                       "builds_allowed": self.builds_allowed, "briefing": "You are sworn to Austria.", "ready": self.me_ready},
                "board": {"ITALY": {"units": ["A ROM", "F NAP"], "centres": ["ROM", "NAP"]},
                          "AUSTRIA": {"units": ["A VIE"], "centres": ["VIE"]}}}

    def legal(self):
        return {"phase": self.phase, "orders": self.legal_orders, "builds_allowed": self.builds_allowed}

    def check(self, orders):
        verdicts = [{"order": o, "valid": "BAD" not in o} | ({} if "BAD" not in o else
                    {"code": "NOT_ADJACENT", "reason": f"{o} cannot reach", "suggestions": ["A ROM - APU"]}) for o in orders]
        return {"phase": self.phase, "valid": all(v["valid"] for v in verdicts), "verdicts": verdicts}

    def submit(self, orders):
        check = self.check(orders)
        self.submits.append(list(orders))
        if check["valid"]:
            self.stored = list(orders)
        return check["valid"], check

    def orders(self):
        return {"orders": list(self.stored)}

    def ready(self, stage, round):
        if self.ready_error:
            raise self.ready_error
        self.readies.append((stage, round))
        self.me_ready = True

    def send_message(self, to, text):
        if self.stage != "negotiation":
            raise ApiError(409, {"code": "WRONG_STAGE", "detail": "Messages can only be sent during negotiation"})
        self.sent.append((to, text))
        return {"id": str(len(self.sent)), "text": text}

    def messages(self, after=None, with_seat=None):
        start = int(after or 0)
        new = [m for m in self.inbox if int(m["id"]) > start]
        return {"messages": new, "cursor": new[-1]["id"] if new else str(start)}

    def result(self, phase):
        return self.results[phase]

    def write_note(self, kind, text):
        self.notes.append((kind, text))
        return {"id": str(len(self.notes))}

    def events(self, after, wait):
        return {"events": [], "cursor": after or "0"}

    # test helpers
    def next_stage(self, phase, stage, round=None):
        self.phase, self.stage, self.round, self.me_ready = phase, stage, round, False


class ScriptedLlm:
    """Replies in order; each reply is a Reply or a callable(messages, tools) -> Reply."""

    def __init__(self, replies=()):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, tools):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": [t["function"]["name"] for t in tools]})
        if not self.replies:
            return Reply(text="(nothing more)")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r(messages, tools) if callable(r) else r
