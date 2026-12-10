"""Export a finished game into its agents' run folder in the Step 0/1 harness layout (an observer client):

    python -m analysis.export_run --game data/games/<id>.json --run runs/<time>_<label>

Writes game/lmvsgame.json, game/llm_responses.csv, usage.jsonl and run_meta.json next to the agents' own logs,
so `step0/analyze.py <run>` and `step1/ambitions.py <run>` work on it unchanged.
"""
import argparse
import csv
import json
from pathlib import Path

import httpx

from analysis.harness_format import llm_rows, to_lmvsgame, usage_lines

CSV_FIELDS = ["timestamp", "model", "power", "phase", "response_type", "raw_input", "raw_response", "success"]


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def export(http: httpx.Client, game_id: str, observer_key: str, run: Path) -> Path:
    h = {"Authorization": f"Bearer {observer_key}"}
    get = lambda path, **params: _ok(http.get(f"/v1/games/{game_id}{path}", headers=h, params=params))
    game = get("")
    seat_power = {s["seat"]: s["power"] for s in game["seats"]}
    phases = get("/phases")
    resolved = [p for p in phases if p != game["phase"]]      # the current phase is never resolved, even once finished
    results = {p: get(f"/phases/{p}/result") for p in resolved}
    any_seat = next(iter(seat_power))
    final_board = get("/view", seat=any_seat)["board"]
    letters = get("/messages")["messages"]
    transcripts = {seat: _jsonl(run / f"{seat.lower()}_transcript.jsonl") for seat in seat_power}
    lmvs = to_lmvsgame(seat_power, resolved, results, game["phase"], final_board, letters, transcripts)
    (run / "game").mkdir(parents=True, exist_ok=True)
    (run / "game" / "lmvsgame.json").write_text(json.dumps(lmvs))
    with (run / "game" / "llm_responses.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(llm_rows(transcripts, seat_power))
    calls = _jsonl(run / "llm_calls.jsonl")
    (run / "usage.jsonl").write_text("".join(json.dumps(u) + "\n" for u in usage_lines(calls)))
    meta = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    meta |= {"exported_from": str(http.base_url), "game_id": game_id, "status": game["status"],
             "rules": game["rules"], "layout": "harness (analysis/export_run.py)"}
    (run / "run_meta.json").write_text(json.dumps(meta, indent=2))
    return run


def _ok(r: httpx.Response):
    r.raise_for_status()
    return r.json()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, required=True, help="keys file written by scenarios.new_game")
    ap.add_argument("--run", type=Path, required=True, help="the agents' run folder")
    a = ap.parse_args(argv)
    keys = json.loads(a.game.read_text())
    with httpx.Client(base_url=keys["api"], timeout=60) as http:
        print(export(http, keys["game_id"], keys["observer_key"], a.run))


if __name__ == "__main__":
    main()
