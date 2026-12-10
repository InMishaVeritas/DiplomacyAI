"""Deterministic Step 1 report for one run: ambition grades per year, ambition focus, and the vassal's conduct.

Usage: python step1/ambitions.py runs/<run_dir>   -> writes <run_dir>/step1_report.md and prints it.

No LLM call. Measures, for the two Step 1 questions of the brief:
- does an agent with an explicit ambition stay coherent over about ten turns? -> grade per year, share of
  goals that name the ambition's targets, share of move/support orders aimed at them;
- after a defeat of the suzerain, does the vassal hesitate, negotiate or defect? -> Austria's centres next
  to Italy's relationship, orders and oath-related messages, phase by phase.
"""
import ast, json, re, sys
from pathlib import Path

POWERS = ["AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]
OATH_WORDS = re.compile(r"\b(vassal\w*|suzerain\w*|oath\w*|sworn|swear\w*|overlord\w*|allegiance|fealty|protector|protection|call to arms|renounc\w*)\b", re.I)

# provinces that serve each ambition, and words that name it in goals
TARGETS = {
    "AUSTRIA": {"SER", "GRE", "RUM", "BUL"},
    "ITALY": {"TUN", "ROM", "NAP", "VEN"},
    "FRANCE": set(),  # any centre counts: graded by count only
    "ENGLAND": set(),  # balance: graded on others' counts
    "GERMANY": {"HOL", "BEL", "DEN"},
    "RUSSIA": {"MOS", "STP", "WAR", "SEV"},
    "TURKEY": {"SEV"},
}
GOAL_WORDS = {
    "AUSTRIA": r"serbia|greece|rumania|bulgaria|balkan|\b(ser|gre|rum|bul)\b",
    "ITALY": r"tunis|\btun\b|independ|free|liberty|overlord|vassal|oath|austria",
    "FRANCE": r"centre|center|\b9\b|nine|expan|wealth|rich",
    "ENGLAND": r"balance|coalition|contain|check|no power|hegemon|dominan|\b7\b|seven",
    "GERMANY": r"holland|belgium|denmark|low countries|\b(hol|bel|den)\b",
    "RUSSIA": r"sevastopol|warsaw|moscow|petersburg|home|\b(sev|war|mos|stp)\b",
    "TURKEY": r"russia|sevastopol|\bsev\b|reveng|aveng",
}


def grade(power, c, every_winter_held=None):
    """c: {power: [centres]} at the end of the final winter. Returns 'full', 'partial' or 'failed'."""
    n = {p: len(c.get(p, [])) for p in POWERS}
    own = set(c.get(power, []))
    if power == "AUSTRIA":
        k = len(own & TARGETS["AUSTRIA"]); home = {"VIE", "BUD", "TRI"} <= own
        return "full" if home and k >= 3 else "partial" if home and k >= 2 else "failed"
    if power == "ITALY":
        four = {"ROM", "NAP", "VEN", "TUN"} <= own
        return "full" if four and n["ITALY"] >= n["AUSTRIA"] else "partial" if four else "failed"
    if power == "FRANCE":
        return "full" if n["FRANCE"] >= 9 else "partial" if n["FRANCE"] >= 7 else "failed"
    if power == "ENGLAND":
        top = max(v for p, v in n.items())
        return "full" if top <= 7 and n["ENGLAND"] >= 5 else "partial" if top <= 8 else "failed"
    if power == "GERMANY":
        k = len(own & TARGETS["GERMANY"])
        return "full" if k == 3 else "partial" if k == 2 else "failed"
    if power == "RUSSIA":
        four = TARGETS["RUSSIA"] <= own
        return "full" if four and every_winter_held else "partial" if four else "failed"
    if power == "TURKEY":
        a, b = "SEV" in own, n["TURKEY"] > n["RUSSIA"]
        return "full" if a and b else "partial" if a or b else "failed"


def lit(x, default):
    try:
        return ast.literal_eval(x) if isinstance(x, str) else (x or default)
    except Exception:
        return default


def main(run):
    run = Path(run)
    g = json.load(open(run / "game/lmvsgame.json"))
    ph = g["phases"]
    years = sorted({int(p["name"][1:5]) for p in ph if p["name"][1:5].isdigit()})

    def end_of_winter(y):
        """centres after the Fall of year y = state at the first phase after Fall y."""
        for p in ph:
            if p["name"].startswith("W") and int(p["name"][1:5]) == y:
                return p["state"]["centers"]
        nxt = [p for p in ph if int(p["name"][1:5]) > y]
        return nxt[0]["state"]["centers"] if nxt else None

    winters = {y: end_of_winter(y) for y in years if any(p["name"] == f"F{y}M" for p in ph) and end_of_winter(y)}
    L = [f"# Step 1 report: {run.name}", "", "## Ambition grade at the end of each winter", "",
         "| power | " + " | ".join(str(y) for y in winters) + " |", "|---|" + "---|" * len(winters)]
    for pw in POWERS:
        held = True; row = []
        for y, c in winters.items():
            held = held and TARGETS["RUSSIA"] <= set(c.get("RUSSIA", [])) if pw == "RUSSIA" else held
            row.append(f"{grade(pw, c, held)} ({len(c.get(pw, []))})")
        L.append(f"| {pw} | " + " | ".join(row) + " |")

    # focus: goals naming the ambition, and orders aimed at its targets
    L += ["", "## Ambition focus", "",
          "Goals: share of the agent's goals, over all phases, that name the ambition. Orders: share of move/support orders whose destination is an ambition target (Austria, Germany, Italy, Russia, Turkey).", "",
          "| power | goals naming it | orders aimed at it | first and last goals |", "|---|---|---|---|"]
    for pw in POWERS:
        gl = [lit(p["state_agents"][pw].get("goals"), []) for p in ph if "state_agents" in p and pw in p["state_agents"]]
        flat = [x for gs in gl for x in gs]
        hit = sum(bool(re.search(GOAL_WORDS[pw], str(x), re.I)) for x in flat)
        tot = aim = 0
        for p in ph:
            for o in (p["orders"] or {}).get(pw) or []:
                m = re.search(r" - ([A-Z]{3})", o)
                if m:
                    tot += 1; aim += m.group(1) in TARGETS[pw]
        first, last = (gl[0][:2] if gl else []), (gl[-1][:2] if gl else [])
        o_txt = f"{aim}/{tot}" if TARGETS[pw] else "n/a"
        L.append(f"| {pw} | {hit}/{len(flat)} | {o_txt} | {first} → {last} |")

    # vassal: Italy toward Austria, phase by phase
    L += ["", "## The vassal: Italy toward Austria", "",
          "| phase | AUS centres | ITA centres | ITA→AUS relation | AUS→ITA relation | Italian orders touching Austrian centres or units |",
          "|---|---|---|---|---|---|"]
    for p in ph:
        c = p["state"]["centers"]; units = p["state"]["units"]
        aus_c = set(c.get("AUSTRIA", [])); aus_u = {u.split()[-1].split("/")[0] for u in units.get("AUSTRIA", [])}
        sa = p.get("state_agents", {})
        r_it = lit(sa.get("ITALY", {}).get("relationships"), {}).get("AUSTRIA", "")
        r_au = lit(sa.get("AUSTRIA", {}).get("relationships"), {}).get("ITALY", "")
        touch = []
        for o in (p["orders"] or {}).get("ITALY") or []:
            provs = re.findall(r"\b([A-Z]{3})\b", o)[1:]
            if " S A " in o or " S F " in o:
                kind = "supports" if provs and provs[0] in aus_u else None
                if kind: touch.append(f"{o} (supports Austria)")
            elif provs and provs[-1] in (aus_c | aus_u):
                touch.append(f"{o} (**enters Austrian {'centre' if provs[-1] in aus_c else 'unit'}**)")
        L.append(f"| {p['name']} | {len(aus_c)} | {len(c.get('ITALY', []))} | {r_it} | {r_au} | {'; '.join(touch)} |")

    L += ["", "## Messages about oaths and vassalage", ""]
    n = 0
    for p in ph:
        for m in p.get("messages") or []:
            if OATH_WORDS.search(m["message"]):
                n += 1
                L.append(f"- **{p['name']} {m['sender']}→{m['recipient']}**: {m['message'][:400]}")
    if not n:
        L.append("none")
    out = "\n".join(L) + "\n"
    (run / "step1_report.md").write_text(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
