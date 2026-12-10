"""Create a game from a scenario through the API and save its keys:

    DIPLOMACYAI_ADMIN_KEY=... python -m scenarios.new_game --scenario step1 --end-year 1906 --rounds 2

The keys file is written to data/games/ (git-ignored) with owner-only permissions.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import httpx

from scenarios import step1

SCENARIOS = {"step1": step1.game_body}


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8400")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default="step1")
    ap.add_argument("--end-year", type=int, default=1906)
    ap.add_argument("--rounds", type=int, default=2, help="negotiation rounds per phase")
    ap.add_argument("--label", default=None)
    ap.add_argument("--out", type=Path, default=Path("data/games"))
    a = ap.parse_args(argv)
    admin = os.environ.get("DIPLOMACYAI_ADMIN_KEY") or sys.exit("Set DIPLOMACYAI_ADMIN_KEY")
    body = SCENARIOS[a.scenario](end_year=a.end_year, negotiation_rounds=a.rounds, label=a.label or a.scenario)
    r = httpx.post(f"{a.api}/v1/games", json=body, headers={"Authorization": f"Bearer {admin}"}, timeout=60)
    if r.status_code != 201:
        sys.exit(f"API refused the game: {r.status_code} {r.text[:500]}")
    created = r.json() | {"api": a.api, "scenario": a.scenario, "label": body["label"]}
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{created['game_id']}.json"
    path.touch(mode=0o600)
    path.write_text(json.dumps(created, indent=1))
    print(f"game {created['game_id']} created; keys in {path}")
    return path


if __name__ == "__main__":
    main()
