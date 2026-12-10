"""Run LLM seats on a game: python -m agents --game data/games/<id>.json --model ... --provider ... --budget 2.5

Every seat in the keys file is played. The OpenRouter key comes from OPENROUTER_API_KEY or the project's .env.
Outputs (per-seat transcripts, one line per model call with its cost) go to runs/<time>_<tag>/.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from agents.domain.budget import CostMeter
from agents.domain.seat import Settings
from agents.runner import run_threads
from agents.wiring import make_agents, openrouter_factory


def _openrouter_key() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    env = Path(__file__).resolve().parents[1] / ".env"
    for line in env.read_text().splitlines() if env.exists() else []:
        name, _, value = line.partition("=")
        if name.strip() == "OPENROUTER_API_KEY":
            return value.strip().strip('"').strip("'")
    sys.exit("Set OPENROUTER_API_KEY")


def _code_version() -> dict:
    root = Path(__file__).resolve().parents[1]
    git = lambda *args: subprocess.run(["git", *args], cwd=root, capture_output=True, text=True).stdout.strip()
    return {"code_commit": git("rev-parse", "HEAD"), "code_dirty": bool(git("status", "--porcelain"))}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, required=True, help="keys file written by scenarios.new_game")
    ap.add_argument("--seats", nargs="*", help="play only these seats (default: all)")
    ap.add_argument("--model", default="deepseek/deepseek-v3.2")
    ap.add_argument("--provider", default="featherless/fp8", help="single OpenRouter provider, no fallback; '' disables the pin")
    ap.add_argument("--budget", type=float, default=2.5, help="USD cap for the whole run")
    ap.add_argument("--max-tokens", type=int, default=4000)
    ap.add_argument("--no-reasoning", action="store_true")
    ap.add_argument("--max-tool-steps", type=int, default=12)
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", type=Path, default=Path("runs"))
    a = ap.parse_args(argv)

    game = json.loads(a.game.read_text())
    keys = {s: k for s, k in game["seat_keys"].items() if not a.seats or s in a.seats}
    out = a.out / f"{time.strftime('%Y%m%d_%H%M%S')}_{game.get('label', 'game')}{'_' + a.tag if a.tag else ''}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps({"game_id": game["game_id"], "api": game["api"], "seats": sorted(keys),
                                              "model": a.model, "provider": a.provider, "budget": a.budget,
                                              "max_tokens": a.max_tokens, "reasoning": not a.no_reasoning, **_code_version()}, indent=1))
    meter = CostMeter(a.budget)
    llm_for = openrouter_factory(_openrouter_key(), a.model, a.provider or None, meter, out, max_tokens=a.max_tokens,
                                 reasoning=False if a.no_reasoning else None)
    api_http = httpx.Client(base_url=game["api"], timeout=90)          # above the 25 s long-poll wait
    agents = make_agents(api_http, game["game_id"], keys, llm_for, out, Settings(max_tool_steps=a.max_tool_steps))
    t0 = time.time()
    outcome = run_threads(agents, wait_seconds=25)
    failures = {s: ag.failures for s, ag in agents.items() if ag.failures}
    summary = {"outcome": outcome, "spent_usd": round(meter.spent, 4), "seconds": round(time.time() - t0), "failures": failures}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"RUN_DIR={out} cost=${meter.spent:.4f} time={summary['seconds']}s outcome={outcome}")


if __name__ == "__main__":
    main()
