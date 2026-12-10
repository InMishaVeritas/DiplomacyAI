"""Seats act at the same moment: no ready mark may be lost, and each stage advances exactly once."""
import threading
import time

from api.adapters.sqlite_store import SqliteStore
from api.service import GameService
from api.tests.fakes import FakeEngine
from api.tests.test_service import ADMIN, T0

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]


class SlowStore(SqliteStore):
    def get_game(self, game_id):
        g = super().get_game(game_id)
        time.sleep(0.01)                     # widen the window between read and write
        return g


def test_simultaneous_ready_marks_are_all_counted():
    svc = GameService(engine=FakeEngine(), store=SlowStore(":memory:"), now=lambda: T0)
    created = svc.create_game(ADMIN, {"map": "standard", "seats": [{"seat": p, "power": p} for p in POWERS],
                                      "rules": {"negotiation_rounds": 2}})
    gid = created["game_id"]
    seats = [svc.authenticate(k) for k in created["seat_keys"].values()]
    threads = [threading.Thread(target=svc.ready, args=(p, gid, "negotiation", 1)) for p in seats]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    g = svc.game(seats[0], gid)
    assert (g["stage"], g["round"]) == ("negotiation", 2)
    assert [e["type"] for e in svc.events(seats[0], gid)["events"]].count("round_started") == 1
