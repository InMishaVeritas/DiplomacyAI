"""Compare rule posture with model posture in AI-only games (ADR-002, milestone 6).

    python -m play.compare_posture qwen2.5:14b [--end-year 1904] [--out docs/bench/posture.md]

Starts its own engine and API on spare ports, plays the Step 1 scenario in seasons with seven courts twice (rules
posture, then the model's), and reads both games as an observer: centres, offers and answers, promises kept and
broken, attacks, and each court's sealed intents. The courts play in threads, so timing varies a rerun a little.
"""
import argparse
import json
import os
import secrets
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
API_PORT, ENGINE_PORT = 8420, 8421
HOSTILE_ACTS = {"attacked_unit", "dislodged_unit", "captured_centre"}


def play(model: str, posture: str, end_year: int, work: Path, reader=None) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    api = f"http://127.0.0.1:{API_PORT}"
    env = os.environ | {"DIPLOMACYAI_ADMIN_KEY": secrets.token_urlsafe(16)}
    py = sys.executable
    procs = [subprocess.Popen([py, "-m", "engine", "--db", str(work / "engine.db"), "--port", str(ENGINE_PORT)], cwd=ROOT, env=env,
                              stdout=open(work / "engine.log", "w"), stderr=subprocess.STDOUT),
             subprocess.Popen([py, "-m", "api", "--db", str(work / "api.db"), "--port", str(API_PORT),
                               "--engine", f"http://127.0.0.1:{ENGINE_PORT}"], cwd=ROOT, env=env,
                              stdout=open(work / "api.log", "w"), stderr=subprocess.STDOUT)]
    try:
        for _ in range(120):
            try:
                httpx.get(f"{api}/docs"), httpx.get(f"http://127.0.0.1:{ENGINE_PORT}/docs")
                break
            except httpx.HTTPError:
                time.sleep(0.25)
        out = subprocess.run([py, "-m", "scenarios.new_game", "--api", api, "--end-year", str(end_year), "--rounds", "0",
                              "--label", f"posture_{posture}", "--out", str(work / "games")], cwd=ROOT, env=env,
                             capture_output=True, text=True)
        if out.returncode:
            raise SystemExit(f"new_game failed: {out.stderr[-2000:]}")
        keys = Path(out.stdout.split("keys in ")[-1].strip())
        t0 = time.monotonic()
        subprocess.run([py, "-m", "play", "--game", str(keys), "--model", model, "--posture", posture, "--wait", "5"],
                       cwd=ROOT, env=env, stdout=open(work / "court.log", "w"), stderr=subprocess.STDOUT, check=True)
        return (reader or read_game)(api, json.loads(keys.read_text()), keys.with_suffix(".llm.jsonl"), time.monotonic() - t0)
    finally:
        for p in reversed(procs):
            p.terminate()
        for p in procs:
            p.wait(timeout=30)                             # free the ports before the next game


def read_game(api: str, created: dict, llm_log: Path, seconds: float) -> dict:
    gid, h = created["game_id"], {"Authorization": f"Bearer {created['observer_key']}"}
    get = lambda path, **params: httpx.get(f"{api}/v1/games/{gid}{path}", headers=h, params=params, timeout=30).json()
    seats = list(created["seat_keys"])
    board = get("/view", seat=seats[0])["board"]
    msgs = get("/messages")["messages"]
    offers = [m for m in msgs if (m.get("content") or {}).get("kind") == "proposal"]
    answers = Counter(m["content"]["answer"] for m in msgs if (m.get("content") or {}).get("kind") == "answer")
    commitments = get("/commitments")["commitments"]
    verdicts = Counter(v["verdict"] for c in commitments for v in c["verdicts"])
    broken_by = Counter(c["term"]["by"] for c in commitments for v in c["verdicts"] if v["verdict"] == "broken")
    acts, cursor = [], None
    while True:
        page = get("/acts", **({"after": cursor} if cursor else {}))
        acts += page["acts"]
        if not page["acts"] or page["cursor"] == cursor:
            break
        cursor = page["cursor"]
    attacks = Counter(frozenset((a["by"], a["against"])) for a in acts if a["type"] in HOSTILE_ACTS and a.get("against"))
    intents = {s: [n for n in get("/notes", seat=s)["notes"] if n["kind"] == "intent"] for s in seats}
    calls = [json.loads(x) for x in llm_log.read_text().splitlines()] if llm_log.exists() else []
    return {"seconds": round(seconds), "centres": {s: len(b.get("centres", [])) for s, b in board.items()},
            "offers": len(offers), "answers": dict(answers), "commitments": len(commitments), "verdicts": dict(verdicts),
            "broken_by": dict(broken_by), "attacks": len([a for a in acts if a["type"] in HOSTILE_ACTS]),
            "pairs_at_war": len(attacks), "intents": intents,
            "calls": len(calls), "failed": sum(not c["ok"] for c in calls),
            "median_s": statistics.median(c["s"] for c in calls) if calls else 0}


def report(model: str, end_year: int, games: dict) -> str:
    r, m = games["rules"], games["model"]
    rows = [("centres (end)", lambda g: ", ".join(f"{s} {n}" for s, n in sorted(g["centres"].items(), key=lambda x: -x[1]))),
            ("offers made", lambda g: g["offers"]), ("accepted / refused", lambda g: f"{g['answers'].get('accept', 0)} / {g['answers'].get('refuse', 0)}"),
            ("commitments", lambda g: g["commitments"]),
            ("verdicts kept / broken", lambda g: f"{g['verdicts'].get('kept', 0)} / {g['verdicts'].get('broken', 0)}"),
            ("broken by", lambda g: ", ".join(f"{s} {n}" for s, n in sorted(g["broken_by"].items())) or "nobody"),
            ("hostile acts", lambda g: g["attacks"]), ("pairs that fought", lambda g: g["pairs_at_war"]),
            ("model calls (failed), median s", lambda g: f"{g['calls']} ({g['failed']}), {g['median_s']}"),
            ("wall time s", lambda g: g["seconds"])]
    out = ["# Posture: rules against the model (ADR-002, milestone 6)", "",
           f"Generated by `python -m play.compare_posture {model}` on {time.strftime('%Y-%m-%d')}: the Step 1 scenario, "
           f"seven courts, seasons, to the end of {end_year}. Letters are templates in both (no person to read them). The courts play in threads, so a rerun varies a little.", "",
           "| | rules posture | model posture |", "|---|---|---|"]
    out += [f"| {name} | {f(r)} | {f(m)} |" for name, f in rows]
    out += ["", "## The model's sealed intents, court by court", ""]
    for seat, notes in sorted(m["intents"].items()):
        out += [f"### {seat}", ""] + [f"- **{n['phase']}** {n['text'].split(': ', 1)[-1]}" for n in notes] + [""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--end-year", type=int, default=1904)
    ap.add_argument("--out", type=Path, default=ROOT / "docs/bench/posture.md")
    a = ap.parse_args()
    run = ROOT / "runs" / time.strftime("%Y%m%d_%H%M%S_posture_compare")
    games = {}
    for posture in ("rules", "model"):
        print(f"== {posture} posture", flush=True)
        games[posture] = play(a.model, posture, a.end_year, run / posture)
        print({k: v for k, v in games[posture].items() if k != "intents"}, flush=True)
    (run / "summary.json").write_text(json.dumps(games, indent=1, default=str))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(report(a.model, a.end_year, games))
    print(f"report: {a.out}\nraw: {run}")


if __name__ == "__main__":
    main()
