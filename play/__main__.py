"""Play the AI seats of a game with court AIs, their letters written and read and their posture set by a local model:

    python -m play --game data/games/<id>.json --human ITALY [--model qwen2.5:14b] [--posture model|rules]
                   [--ollama http://127.0.0.1:11434]

With --model off (or no model reachable), this is `python -m court`: the courts write their templates, leave free
text unread and keep their rules posture. --posture rules keeps the model for letters only. Model calls are logged
next to the keys file (<game>.llm.jsonl).
"""
import argparse
import json
from pathlib import Path

import httpx

from agents.wiring import ollama_counsel, ollama_language
from court.runner import run_threads
from court.wiring import make_courts
from scenarios.courts import COURTS

ap = argparse.ArgumentParser()
ap.add_argument("--game", type=Path, required=True, help="keys file written by scenarios.new_game")
ap.add_argument("--human", action="append", default=[], help="a seat played by a person (repeatable)")
ap.add_argument("--model", default="off", help="Ollama model for voice, ear and posture, or 'off'")
ap.add_argument("--posture", choices=["model", "rules"], default="model", help="who sets the courts' posture")
ap.add_argument("--ollama", default="http://127.0.0.1:11434")
ap.add_argument("--wait", type=int, default=25, help="long-poll seconds")
a = ap.parse_args()

created = json.loads(a.game.read_text())
unknown = set(a.human) - set(created["seat_keys"])
if unknown:
    raise SystemExit(f"No such seat: {', '.join(sorted(unknown))}")
keys = {s: k for s, k in created["seat_keys"].items() if s not in a.human}

voice = ear = counsel = None
if a.model != "off":
    try:
        names = [m["name"] for m in httpx.get(f"{a.ollama}/api/tags", timeout=5).json()["models"]]
    except (httpx.HTTPError, ValueError, KeyError) as e:
        names, why = [], f"Ollama not reachable at {a.ollama} ({e})"
    else:
        why = f"model {a.model} not pulled (ollama pull {a.model})"
    if a.model in names:
        log = a.game.with_suffix(".llm.jsonl")
        voice, ear = ollama_language(a.model, a.ollama, log_path=log)
        if a.posture == "model":
            counsel = ollama_counsel(a.model, a.ollama, log_path=log)
    else:
        print(f"{why}: courts write templates, leave free text unread and keep their rules posture", flush=True)

http = httpx.Client(base_url=created["api"], timeout=a.wait + 15)
courts = make_courts(http, created["game_id"], keys, COURTS, voice=voice, ear=ear, voice_to=set(a.human), counsel=counsel)
print(f"court AIs playing {', '.join(sorted(courts))} in game {created['game_id']}, language: "
      f"{a.model if voice else 'templates'}, posture: {a.model if counsel else 'rules'}", flush=True)
print(run_threads(courts, wait_seconds=a.wait), flush=True)
for seat, court in courts.items():
    if court.failures:
        print(f"{seat}: {len(court.failures)} failures, last: {court.failures[-1]}", flush=True)
