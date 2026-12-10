"""Run one harness game through OpenRouter with a pinned provider, per-call cost log and a budget cap.

Patches the harness at runtime only; harness/ stays at the commit in HARNESS_COMMIT.
"""
import argparse, hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "harness"


def load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=sorted(p.name for p in (ROOT / "prompts").iterdir() if p.is_dir()), required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--max-year", type=int, default=1903)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=4000)
    ap.add_argument("--model", default="mistralai/mistral-small-3.2-24b-instruct")
    ap.add_argument("--provider", default="parasail/bf16", help="single OpenRouter provider, no fallback; '' disables the pin")
    ap.add_argument("--budget", type=float, default=2.0, help="hard stop, USD, for this run")
    ap.add_argument("--base-url", default="https://openrouter.ai/api/v1")
    ap.add_argument("--end-at-phase", default="")
    ap.add_argument("--no-reasoning", action="store_true")
    ap.add_argument("--no-temperature", action="store_true")
    ap.add_argument("--resume-from", default="", help="earlier run dir whose game is copied and replayed")
    ap.add_argument("--resume-phase", default="", help="phase to replay from, e.g. S1902M (requires --resume-from)")
    a = ap.parse_args()

    load_env()
    if "openrouter.ai" not in a.base_url:
        os.environ["OPENROUTER_API_KEY"] = "stub"
    if not os.environ.get("OPENROUTER_API_KEY"):
        sys.exit("OPENROUTER_API_KEY missing: put it in DiplomacyAI/.env")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_dir = ROOT / "runs" / f"{stamp}_{a.arm}{'_' + a.tag if a.tag else ''}"
    run_dir.mkdir(parents=True)
    if a.resume_from:
        import shutil
        (run_dir / "game").mkdir()
        shutil.copy2(Path(a.resume_from) / "game" / "lmvsgame.json", run_dir / "game" / "lmvsgame.json")
    prompts = ROOT / "prompts" / a.arm
    h = hashlib.sha256()
    for f in sorted(prompts.rglob("*.txt")):
        h.update(str(f.relative_to(prompts)).encode() + b"\0" + f.read_bytes())
    meta = vars(a) | {
        "harness_commit": subprocess.check_output(["git", "-C", str(HARNESS), "rev-parse", "HEAD"], text=True).strip(),
        "harness_dirty": bool(subprocess.check_output(["git", "-C", str(HARNESS), "status", "--porcelain", "-uno"], text=True).strip()),
        "prompts_sha256": h.hexdigest(), "temperature": None if a.no_temperature else 0.0, "started": stamp,
    }
    (run_dir / "run_meta.json").write_text(json.dumps(meta, indent=2))

    os.chdir(HARNESS)
    sys.path.insert(0, str(HARNESS))
    sys.argv = ["lm_game.py", "--run_dir", str(run_dir / "game"), "--max_year", str(a.max_year),
                "--num_negotiation_rounds", str(a.rounds), "--max_tokens", str(a.max_tokens),
                "--models", f"openrouter-{a.model}", "--prompts_dir", str(prompts)]
    if a.end_at_phase:
        sys.argv += ["--end_at_phase", a.end_at_phase]
    if a.resume_phase:
        sys.argv += ["--resume_from_phase", a.resume_phase]

    import asyncio
    from openai import AsyncOpenAI
    import ai_diplomacy.clients as C
    import ai_diplomacy.utils as U

    usage = open(run_dir / "usage.jsonl", "a", buffering=1)
    spent = {"usd": 0.0}
    orig_init = C.OpenRouterClient.__init__

    def init(self, *args, **kw):
        orig_init(self, *args, **kw)
        self.client = AsyncOpenAI(base_url=a.base_url, api_key=self.api_key, timeout=180, max_retries=0)

    async def generate_response(self, prompt, temperature=0.0, inject_random_seed=True):
        system = self.system_prompt
        if inject_random_seed:
            system = f"{C.generate_random_seed()}\n\n{system}"
        body = {"usage": {"include": True}}
        if a.provider:
            body["provider"] = {"order": [a.provider], "allow_fallbacks": False}
        if a.no_reasoning:
            body["reasoning"] = {"enabled": False}
        kw = {} if a.no_temperature else {"temperature": temperature}
        t0 = time.time()
        r = await self.client.chat.completions.create(
            model=self.model_name, max_tokens=self.max_tokens, extra_body=body, **kw,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": prompt + "\n\nPROVIDE YOUR RESPONSE BELOW:"}])
        u = r.usage
        cost = float(getattr(u, "cost", None) or 0.0)
        spent["usd"] += cost
        ok = bool(r.choices and r.choices[0].message.content)
        usage.write(json.dumps({"t": round(t0, 2), "s": round(time.time() - t0, 2), "in": u.prompt_tokens if u else None,
                                "out": u.completion_tokens if u else None,
                                "reasoning": getattr(getattr(u, "completion_tokens_details", None), "reasoning_tokens", None), "usd": cost,
                                "provider": getattr(r, "provider", None), "served": r.model,
                                "finish": r.choices[0].finish_reason if r.choices else None, "ok": ok}) + "\n")
        # Hard exit: the harness swallows ordinary exceptions and would keep playing with fallback holds.
        if spent["usd"] > a.budget:
            print(f"BUDGET CAP HIT: ${spent['usd']:.3f} > ${a.budget}", file=sys.stderr, flush=True)
            os._exit(3)
        if not ok:
            raise ValueError("empty LLM response")
        return r.choices[0].message.content.strip()

    C.OpenRouterClient.__init__ = init
    C.OpenRouterClient.generate_response = generate_response

    import lm_game
    t0 = time.time()
    asyncio.run(lm_game.main())
    print(f"RUN_DIR={run_dir} cost=${spent['usd']:.4f} time={time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
