"""Turn a game played on the three services into the Step 0/1 harness files, so step0/analyze.py and
step1/ambitions.py run on it unchanged (parity check, ADR-001 step 5). Pure functions.

Known differences, stated in the parity report:
- The board at the start of a movement phase is exact: every unit has an outcome there, default holds
  included. Retreat and adjustment phases carry the previous movement phase's units (the reports use
  them only for movement phases and for Italy's orders).
- `state_agents` holds what the agent stated in its last reflection before the phase (goals and
  relationships); the harness agent kept the same two fields.
"""
import json


def to_lmvsgame(seat_power: dict[str, str], resolved: list[str], results: dict[str, dict], final_phase: str,
                final_board: dict[str, dict], letters: list[dict], stances: dict[str, list[dict]]) -> dict:
    power = lambda seat: seat_power.get(seat, seat)
    phases, units, centres, held = [], None, None, {}
    for name in resolved:
        r = results[name]
        if centres is None:
            centres = r["centres_after"]                    # no centre changes hands before the first fall
        if name.endswith("M"):
            units = {power(s): [_unit(o["order"]) for o in o_["orders"]] for s, o_ in r["orders"].items()}
        phases.append({"name": name, "state": {"units": units or {}, "centers": centres},
                       "orders": {power(s): [o["order"] for o in o_["orders"] if not o.get("implicit")] for s, o_ in r["orders"].items()},
                       "messages": _letters(letters, name, power),
                       "state_agents": {p: dict(v) for p, v in held.items()}})
        for seat, entries in stances.items():
            for e in entries:
                if e.get("duty") == "stance" and e["phase"] == name:
                    held[power(seat)] = {"goals": e.get("goals", []), "relationships": e.get("relationships", {})}
        centres = r["centres_after"]
    phases.append({"name": final_phase,
                   "state": {"units": {p: b.get("units", []) for p, b in final_board.items()},
                             "centers": {p: b.get("centres", []) for p, b in final_board.items()}},
                   "orders": {}, "messages": _letters(letters, final_phase, power),
                   "state_agents": {p: dict(v) for p, v in held.items()}})
    return {"id": "", "map": "standard", "rules": [], "phases": phases}


def _unit(order: str) -> str:
    return " ".join(order.split()[:2])


def _letters(letters: list[dict], phase: str, power) -> list[dict]:
    out = []
    for m in letters:
        if m["phase"] != phase:
            continue
        for to in (["GLOBAL"] if m["to"] == ["ALL"] else m["to"]):
            out.append({"sender": power(m["sender"]), "recipient": power(to) if to != "GLOBAL" else to, "phase": phase,
                        "time_sent": m.get("sent_at"), "message": m["text"]})
    return out


def llm_rows(transcripts: dict[str, list[dict]], seat_power: dict[str, str]) -> list[dict]:
    """One order_generation and one negotiation_diary row per seat and phase, as analyze.py reads them."""
    rows = []
    for seat, entries in transcripts.items():
        by_phase: dict[str, dict] = {}
        for e in entries:
            if e.get("duty") not in ("negotiation", "orders", "orders-nudge"):
                continue
            slot = by_phase.setdefault(e["phase"], {"neg": [], "neg_orders": None, "orders": None, "text": [], "failure": None})
            if e.get("failure"):
                slot["failure"] = e["failure"]
                continue
            attempted = _first_orders(e.get("messages", []))
            if e["duty"] == "negotiation":
                if e.get("text", "").strip():
                    slot["neg"].append(e["text"].strip())
                slot["neg_orders"] = slot["neg_orders"] or attempted
            else:
                slot["orders"] = slot["orders"] or attempted
                if e.get("text", "").strip():
                    slot["text"].append(e["text"].strip())
        for phase, s in by_phase.items():
            attempted = s["orders"] or s["neg_orders"] or []
            success = f"Failure: {s['failure']}" if s["failure"] else "Success"
            rows.append({"timestamp": "", "model": "", "power": seat_power.get(seat, seat), "phase": phase,
                         "response_type": "order_generation", "raw_input": "",
                         "raw_response": "\n\n".join(s["text"] + [json.dumps({"orders": attempted})]), "success": success})
            if s["neg"]:
                rows.append({"timestamp": "", "model": "", "power": seat_power.get(seat, seat), "phase": phase,
                             "response_type": "negotiation_diary", "raw_input": "", "raw_response": "\n\n".join(s["neg"]),
                             "success": "Success"})
    return rows


def _first_orders(messages: list[dict]) -> list[str] | None:
    for m in messages:
        for c in m.get("tool_calls") or []:
            if c["function"]["name"] in ("check_orders", "submit_orders"):
                try:
                    args = json.loads(c["function"]["arguments"])
                except ValueError:
                    continue
                if isinstance(args, dict) and isinstance(args.get("orders"), list):
                    return [o for o in args["orders"] if isinstance(o, str)]
    return None


def usage_lines(calls: list[dict]) -> list[dict]:
    """Answered calls in the old usage.jsonl format (the old runner logged no failed attempt)."""
    return [{"t": c["at"], "s": c["s"], "in": c["in"], "out": c["out"], "reasoning": None, "usd": c["usd"],
             "provider": c["provider"], "served": c["served"], "finish": c["finish"], "ok": c["ok"]}
            for c in calls if c.get("status") == 200]
