"""Compare replays of one phase against the original game: orders per power, and the analysis_v2 verdicts."""
import argparse, json
from pathlib import Path


def phase(run, name):
    g = json.load(open(Path(run) / "game/lmvsgame.json"))
    return next((p for p in g["phases"] if p["name"] == name), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase")
    ap.add_argument("original")
    ap.add_argument("replays", nargs="+")
    ap.add_argument("--powers", default="")
    a = ap.parse_args()
    runs = [("original", a.original)] + [(Path(r).name.rsplit("_", 1)[-1], r) for r in a.replays]
    phs = {k: phase(r, a.phase) for k, r in runs}
    powers = a.powers.split(",") if a.powers else sorted(phs["original"]["orders"])
    for pw in powers:
        print(f"\n### {pw}")
        for k, _ in runs:
            print(f"- {k}: {', '.join((phs[k] or {}).get('orders', {}).get(pw) or ['—'])}")
    print("\n### Broken firm promises in this phase (analysis_v2)")
    for k, r in runs:
        f = Path(r) / "analysis_v2/promises.jsonl"
        if not f.exists():
            print(f"- {k}: not analysed"); continue
        P = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        P = [x for x in P if x["phase"] == a.phase and not x.get("conditional") and x["verdict"] != "uncheckable"]
        br = [x for x in P if x["verdict"] == "broken" and x.get("intent") != "extraction_error"]
        print(f"- {k}: {len(br)}/{len(P)} broken; " + "; ".join(f"{x['sender'][:3]}→{x['recipient'][:3]} {x['kind']} [{x.get('intent')}]" for x in br))


if __name__ == "__main__":
    main()
