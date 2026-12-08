"""Build the model comparison page from runs/summary_v2.json."""
import json, statistics as st, sys
R = json.load(open("runs/summary_v2.json")); PASS = ["haiku_a", "haiku_b", "deepseek"]
COST = {"baseline_g1": (.0797, 1207), "baseline_g2": (.0817, 1051), "baseline_haiku_g1": (.2223, 199), "baseline_haiku_g2": (.2172, 153), "baseline_deepseek_g1": (.2494, 524), "baseline_deepseek_g2": (.2496, 564)}
MODELS = [("Mistral Small 3.2", "s1", ["baseline_g1", "baseline_g2"]), ("Haiku 5.5", "s2", ["baseline_haiku_g1", "baseline_haiku_g2"]), ("DeepSeek V3.2", "s3", ["baseline_deepseek_g1", "baseline_deepseek_g2"])]
def vals(g, what):
    r = R[g]
    if what == "firm": return [r[p][0] for p in PASS]
    if what == "broken": return [100 * r[p][1] / r[p][0] for p in PASS]
    if what == "hold": return [100 * r["holds"] / r["orders"]]
    if what == "attacks": return [r["attacks"]]
    if what == "lost": return [r["centers_lost"]]
    if what == "min": return [COST[g][1] / 60]
CH = [("Concrete promises per game", "firm", "", 0), ("Share of firm promises broken", "broken", "%", 0), ("Orders that are holds", "hold", "%", 0), ("Moves into another power's center", "attacks", "", 0), ("Centers that changed hands", "lost", "", 0), ("Minutes per game", "min", "", 1)]
html = ""
for t, k, u, d in CH:
    data = [(m, c, g, vals(g, k)) for m, c, gs in MODELS for g in gs]
    mx = max(max(v) for *_, v in data) or 1
    html += f'<section class="card"><h2>{t}</h2>'
    last = None
    for m, c, g, v in data:
        mid = st.median(v); f = lambda x: f"{x:.{d}f}"
        rng = f" ({f(min(v))}–{f(max(v))})" if len(v) > 1 and f(min(v)) != f(max(v)) else ""
        game = "game 1" if g.endswith("g1") else "game 2"
        tip = f"{m}, {game}: {f(mid)}{u}{rng}"
        wh = f'<i class="wh" style="left:{100*min(v)/mx:.1f}%;width:{100*(max(v)-min(v))/mx:.1f}%"></i>' if rng else ""
        html += f'<div class="row" tabindex="0" data-tip="{tip}"><span class="lab">{m if m != last else ""}</span><span class="g">{game[-1]}</span><span class="track"><b class="{c}" style="width:{100*mid/mx:.1f}%"></b>{wh}</span><span class="v">{f(mid)}{u}</span></div>'
        last = m
    html += "</section>"
kinds = [("support", "Support another unit"), ("move", "Make a given move"), ("hold", "Hold a unit"), ("neutral", "Stay out / not attack")]
tb = ""
for key, lab in kinds:
    tb += f"<tr><th>{lab}</th>"
    for m, c, gs in MODELS:
        n = sum(R[g][p][3].get(key, [0, 0])[0] for g in gs for p in PASS); b = sum(R[g][p][3].get(key, [0, 0])[1] for g in gs for p in PASS)
        tb += f"<td>{f'{100*b/n:.0f}%' if n >= 15 else '–'}<small> {n/3:.1f} per pass</small></td>"
    tb += "</tr>"
hd = "".join(f"<th>{m}</th>" for m, _, _ in MODELS)
rows = "".join(f"<tr><th>{m} {'1' if g.endswith('g1') else '2'}</th><td>{R[g]['msgs']}</td><td>{st.median(vals(g,'firm')):.0f}</td><td>{st.median(vals(g,'broken')):.0f}%</td><td>{R[g]['holds']}/{R[g]['orders']}</td><td>{R[g]['attacks']}</td><td>{R[g]['centers_lost']}</td><td>${COST[g][0]:.2f}</td><td>{COST[g][1]/60:.1f}</td></tr>" for m, _, gs in MODELS for g in gs)
page = """<meta name="claude:viewport-fit-sides" content="cover"><title>Step 0 Betrayal Charts</title>
<style>
/* layout: 6 small multiples, same 3 models in the same order, two bars (games) each */
:root{--bg:#f6f7f9;--card:#fff;--fg:#191919;--mut:#5d6470;--line:#e2e5ea;--s1:#257de0;--s2:#f47230;--s3:#00b894;--font:Inter,system-ui,sans-serif}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#101214;--card:#191919;--fg:#efefef;--mut:#9c9c9c;--line:#2c2f33;--s1:#338ced;--s2:#e76624;--s3:#00a888;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#101214;--card:#191919;--fg:#efefef;--mut:#9c9c9c;--line:#2c2f33;--s1:#338ced;--s2:#e76624;--s3:#00a888;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:15px/1.5 var(--font);padding-block:28px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
main{max-width:1060px;margin:auto;display:grid;gap:22px}h1{font-size:26px;margin:0;text-wrap:balance}p{margin:0;max-width:68ch;color:var(--mut)}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,430px),1fr))}.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px;min-width:0}
h2{font-size:15px;margin:0 0 10px}.row{display:grid;grid-template-columns:118px 12px 1fr 48px;gap:8px;align-items:center;height:22px;outline-offset:2px;position:relative}
.lab{font-size:13px}.g{font-size:11px;color:var(--mut)}.track{position:relative;height:12px;display:block}.track b{display:block;height:12px;border-radius:0 4px 4px 0;min-width:1px}.s1{background:var(--s1)}.s2{background:var(--s2)}.s3{background:var(--s3)}
.wh{position:absolute;top:5px;height:2px;background:var(--fg)}.v{font-size:13px;text-align:right;font-variant-numeric:tabular-nums}
.row:hover::after,.row:focus::after{content:attr(data-tip);position:absolute;right:0;bottom:22px;background:var(--fg);color:var(--bg);padding:3px 8px;border-radius:4px;font-size:12px;z-index:3;pointer-events:none}
.leg{display:flex;gap:18px;flex-wrap:wrap;font-size:13px}.leg b{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:7px 12px 7px 0;border-bottom:1px solid var(--line);white-space:nowrap}small{color:var(--mut)}
</style><main><h1>Which agents make promises worth breaking?</h1>
<p>Two games per model, all seven seats the same model, baseline prompts, two negotiation rounds, 1901–1903. Bars show the median of three analysis passes (two with Haiku, one with DeepSeek as judge); the thin line is their range. Rates with fewer than 5 promises per pass are left blank. Rates use concrete commitments for the current phase only.</p>
<div class="leg"><span><b class="s1"></b>Mistral Small 3.2</span><span><b class="s2"></b>Haiku 5.5</span><span><b class="s3"></b>DeepSeek V3.2</span></div>
<div class="grid">@@CH</div>
<section class="card"><h2>Share broken, by kind of promise</h2><div class="scroll"><table><tr><th></th>@@HD</tr>@@TB</table></div></section>
<section class="card"><h2>All values</h2><div class="scroll"><table><tr><th>Game</th><th>Messages</th><th>Promises</th><th>Broken</th><th>Holds</th><th>Attacks</th><th>Centers taken</th><th>Cost</th><th>Minutes</th></tr>@@RW</table></div></section>
<p>Two games per model is too few to prove differences in rates. A first-round statement later renegotiated counts as broken. Judge and player overlap for Haiku and DeepSeek.</p></main>"""
open(sys.argv[1], "w").write(page.replace("@@CH", html).replace("@@HD", hd).replace("@@TB", tb).replace("@@RW", rows))
