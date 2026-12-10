"""Play the AI seats of a game with court AIs (no model):

    python -m court --game data/games/<id>.json --human ITALY [--scenario step1]

The keys file is the one scenarios/new_game.py wrote. Every seat but the human ones is played until the game ends.
"""
import argparse
import json
from pathlib import Path

import httpx

from court.runner import run_threads
from court.wiring import make_courts
from scenarios.courts import COURTS

ap = argparse.ArgumentParser()
ap.add_argument("--game", type=Path, required=True, help="keys file written by scenarios.new_game")
ap.add_argument("--human", action="append", default=[], help="a seat played by a person (repeatable)")
ap.add_argument("--wait", type=int, default=25, help="long-poll seconds")
a = ap.parse_args()
created = json.loads(a.game.read_text())
keys = {s: k for s, k in created["seat_keys"].items() if s not in a.human}
unknown = set(a.human) - set(created["seat_keys"])
if unknown:
    raise SystemExit(f"No such seat: {', '.join(sorted(unknown))}")
http = httpx.Client(base_url=created["api"], timeout=a.wait + 15)
courts = make_courts(http, created["game_id"], keys, COURTS)
print(f"court AIs playing {', '.join(sorted(courts))} in game {created['game_id']}", flush=True)
print(run_threads(courts, wait_seconds=a.wait), flush=True)
