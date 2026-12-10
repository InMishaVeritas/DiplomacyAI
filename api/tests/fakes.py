"""In-memory stand-in for the engine, behind the EngineClient port. Knows no Diplomacy rule:
an order containing 'BAD' is invalid, phases follow a scripted list."""
from api.ports import EngineNotFound, EngineRefused

PHASES = ["S1901M", "F1901M", "W1901A", "S1902M", "F1902M", "F1902R", "W1902A", "S1903M"]


class FakeEngine:
    def __init__(self, phases=PHASES, has_orders=None, centres=None):
        self.judged, self.broken_types = [], set()
        self.games = {}
        self._phases = list(phases)
        self.has_orders = has_orders or {}        # phase -> {seat: bool}; default True
        self.centres = centres or {}              # phase -> {power: [..]}
        self.adjudicated = []

    def _g(self, gid):
        if gid not in self.games:
            raise EngineNotFound(gid)
        return self.games[gid]

    def create_game(self, map_name, seats, public_briefing):
        if any(s["power"] == "ATLANTIS" for s in seats):
            raise EngineRefused("no power ATLANTIS")
        gid = f"e{len(self.games) + 1}"
        self.games[gid] = {"seats": seats, "i": 0, "orders": {}, "briefing": public_briefing, "phases": list(self._phases)}
        return gid

    def _phase(self, g):
        return g["phases"][g["i"]]

    def status(self, gid):
        g = self._g(gid)
        ph = self._phase(g)
        return {"phase": ph, "centres": self.centres.get(ph, {}),
                "seats": [{"seat": s["seat"], "power": s["power"], "eliminated": False,
                           "has_orders": self.has_orders.get(ph, {}).get(s["seat"], True)} for s in g["seats"]]}

    def view(self, gid, seat):
        g = self._g(gid)
        s = self._seat(g, seat)
        return {"seat": seat, "phase": self._phase(g), "public_briefing": g["briefing"],
                "me": {"power": s["power"], "units": ["A X"], "centres": ["X"], "home_centres": ["X"], "builds_allowed": 0,
                       "briefing": s.get("briefing", ""), "orders_submitted": seat in g["orders"]},
                "board": {s2["power"]: {"units": [], "centres": [], "observed_at": self._phase(g), "source": "direct",
                                        "reliability": "certain"} for s2 in g["seats"]}}

    def _seat(self, g, seat):
        for s in g["seats"]:
            if s["seat"] == seat:
                return s
        raise EngineNotFound(seat)

    def legal(self, gid, seat):
        return {"X": ["A X H"]}

    def check(self, gid, seat, orders):
        verdicts = [{"order": o, "ok": "BAD" not in o, "normalised": None if "BAD" in o else o.upper(),
                     "code": "ILLEGAL_ORDER" if "BAD" in o else None, "reason": "", "suggestions": []} for o in orders]
        return {"phase": self._phase(self._g(gid)), "verdicts": verdicts, "units_without_order": [],
                "valid": all(v["ok"] for v in verdicts)}

    def submit(self, gid, seat, orders):
        check = self.check(gid, seat, orders)
        if check["valid"]:
            self._g(gid)["orders"][seat] = [o.upper() for o in orders]
        return check["valid"], check

    def submitted(self, gid, seat):
        return self._g(gid)["orders"].get(seat, [])

    def adjudicate(self, gid):
        g = self._g(gid)
        ph = self._phase(g)
        result = {"phase": ph, "orders": {s["seat"]: {"defaulted": s["seat"] not in g["orders"],
                                                       "orders": [{"order": o, "outcome": "succeeded", "implicit": False}
                                                                  for o in g["orders"].get(s["seat"], [])]} for s in g["seats"]},
                  "dislodged": [], "centres_after": {}, "eliminated": []}
        g["orders"] = {}
        g["i"] += 1
        self.adjudicated.append((gid, ph))
        return result

    def acts(self, gid):
        return [{"id": "S1901M-1", "phase": "S1901M", "type": "attacked_unit", "by": "MILAN", "against": "VIENNA",
                 "province": "TRI", "order": "A VEN - TRI", "beneficiary": None, "outcome": "bounced"}]

    def ambition(self, gid, seat):
        s = self._seat(self._g(gid), seat)
        if not s.get("ambition"):
            return None
        return {"seat": seat, "kind": s["ambition"]["kind"], "text": s["ambition"]["text"], "grades": {"1901": "partial"}}

    def fork(self, gid, phase):
        g = self._g(gid)
        new = self.create_game("standard", g["seats"], g["briefing"])
        self.games[new]["i"] = g["phases"].index(phase)
        return new

    def phases(self, gid):
        g = self._g(gid)
        return g["phases"][: g["i"] + 1]

    def describe_map(self, map_name):
        return {"id": map_name, "provinces": [], "powers": []}

    def map_image(self, map_name):
        return {"id": map_name, "view_box": [0, 0, 10, 10], "shapes": [], "units": {}, "centres": {}, "labels": []}

    # --- ADR-002 ----------------------------------------------------------------------
    def judge(self, gid, phase, commitments):
        """Verdict 'broken' when the term's type is listed in self.broken_types, otherwise 'kept'."""
        self.judged.append((phase, [c["id"] for c in commitments]))
        return [{"id": c["id"], "verdict": "broken" if c["term"]["type"] in self.broken_types else "kept"} for c in commitments]

    def simulate(self, gid, orders):
        g = self._g(gid)
        refused = {s: self.check(gid, s, o) for s, o in orders.items() if not self.check(gid, s, o)["valid"]}
        if refused:
            return False, refused
        return True, {"phase": self._phase(g), "orders": {s: {"defaulted": False, "orders": [{"order": o, "outcome": "succeeded"} for o in os]}
                                                          for s, os in orders.items()}, "dislodged": [], "centres_after": {}, "eliminated": []}
