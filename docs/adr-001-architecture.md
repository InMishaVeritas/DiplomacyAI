# ADR-001: Three services: rules engine, API, agent layer

Status: accepted · 2026-12-10 · steps 2 (rules engine), 3 (API service) and 4 (agent layer) done

## Context

Steps 0 and 1 ran on the GoodStartLabs/AI_Diplomacy harness, used unmodified and patched at runtime. It was the right way to test the design cheaply, but it now holds the project back:

- Rules, prompts, memory and the game loop are mixed together (`clients.py`, `agent.py`, `lm_game.py`).
- An LLM call that fails becomes "every unit holds", silently: 51 broad `except` blocks, and no retry on 429s. This distorted the Step 0 and Step 1 data (rate limits caused ~70 lost calls per pair of games).
- Orders are free JSON in a prompt. The engine drops an invalid order without saying why, so the model can't correct itself (`A APU - TUN` without a convoy).
- The seven powers and the standard map are hard-coded in several places (blocks Step 3).
- There is no seat interface: a human seat (Step 2) would mean overriding LLM client methods.

The brief already sets the principles: the engine decides and the LLMs interpret (pillar 3); the LLM is only used where language or intention can't be reduced to rules (pillar 7); the human seat is a seat like the others.

## Decision

Split the system into three services. **Every exchange goes through the API, always.**

```
 Agent layer (LLM seats)   Human client (Step 2)   Analysis tools (observer)
          │                        │                         │
          └──────────────── API service (/v1) ───────────────┘
                                   │  internal only
                            Rules engine
```

### 1. Rules engine

The only source of truth. Deterministic: same state and same orders give the same result. No LLM, no wall clock, no network access other than from the API service.

- State, map (passed as a parameter, never hard-coded), adjudication.
- Order checking with **reason codes**. The `diplomacy` package (Paquette, DATC-compliant) stays the adjudicator, but it drops invalid orders silently, so the wrapper computes the reasons itself from the map: adjacency, coasts, convoy paths, unit ownership.
- Registry of acts: observable facts derived from adjudication (a move into another power's centre, a support given to a foreign unit, a dislodgement, a centre that changes hands). Later: treaty clauses that are breached.
- Grading of the secret ambitions: they are typed conditions, checked against the board.
- Each seat's view: what that seat knows. In v1 the board is public, as in Diplomacy; later the engine decides who learns what, when and from whom (Step 4). The view format carries that from the start: every fact has `observed_at` and `source`.
- Snapshot of the state at every phase, used for forks (replays from a given phase).

Internal interface (not public): `create(map, seats, scenario)`, `load(snapshot)`, `legal_orders(seat)`, `check(seat, orders)`, `adjudicate(orders_by_seat)`, `view(seat)`, `acts()`, `grade_ambitions()`.

### 2. API service

The single entry point, and the contract itself. Defined in `docs/api/openapi.yaml`.

- **Contract**: versioned (`/v1`), typed schemas for game, view, orders, messages, results, acts, events.
- **Rights**: one key per seat. A seat key reads only its own view, inbox and sealed notes, and acts only as itself. An observer key reads everything, read-only. An admin key creates games, forks them and forces stages to close.
- **Clock**: the API service runs the stages of each phase (negotiation rounds, orders, resolution) and the deadlines, then calls the engine to adjudicate. The engine never looks at the time, so replays stay deterministic.
- **Messages**: stored and delivered by the API, never altered. Everything is recorded, so an intercepted letter can become a game event later.
- **Events**: pushed by Server-Sent Events, or read by polling with a cursor. The same cursor allows a full replay of a game.
- **Log**: every call is logged (who, what, when, result). That log, plus the engine's snapshots, is what the analysis tools read.

### 3. Agent layer

Personality, memory, strategy and negotiation. A client of the API like any other, with no special rights.

- One process can run several seats, each with its own key, persona and memory.
- Model client: retries with backoff, a cost log, a budget cap, the model and provider pinned.
- The LLM uses a subset of the API as **tools**: read the view, list legal orders, check orders, submit orders, send a message, read messages. An invalid order comes back with its reason before it is submitted.
- Memory (diary, compaction) is the agent layer's own. At game end it may publish sealed notes through the API (the "reveal of the private journals" from the brief).
- The Step 1 prompts and personas carry over.

### Outside the services

The analysis tools (promise checker, ambition and vassal reports) become observer clients: they read the API and the log, never internal files.

## Consequences

- The human seat and an LLM seat are the same kind of client. Switching a seat between them is a change of key holder.
- The engine can change (Italy map, treaties, information delays) without touching the agents, as long as the contract holds.
- Failures become visible: a seat that hasn't submitted is a status in the API, not silent holds.
- Cost: a rewrite before Step 1 is finished. Estimate 10–20 hours to parity.
- Risk: behaviour may change because of the rewrite itself. Mitigation: a parity check (below) before any new experiment.

## Technical choices (v1)

- Python 3.13, FastAPI and Pydantic for the API (the OpenAPI schema is the reference, the code must match it), SQLite for games, messages, events and the log.
- The engine is its own package and process, called by the API over a narrow internal HTTP interface on localhost.
- The `diplomacy` package as the adjudicator, wrapped. AI_Diplomacy is no longer a dependency; it stays a reference.

## Migration plan

1. Contract: `docs/api/openapi.yaml` (this ADR).
2. Rules engine and its tests: adjudication on known positions, the reason codes, the acts, ambition grading (cases taken from `step1/ambitions.py`).
3. API service: rights, stages and deadlines, events, log. Tests with scripted seats (no LLM).
4. Minimal agent layer: Step 1 personas, diary with compaction, negotiation, orders through tools.
5. **Parity check**: 2 games with the Step 1 setup (DeepSeek V3.2, to 1906, run one after the other), analysed with the existing checker. The numbers should be in the same range as `runs/20261210_*_step1_*`, apart from the expected gains (no lost calls, fewer invalid orders).
6. Then resume Step 1 (vassal after its suzerain's defeat), Step 2 (human client), Step 3 (Italy map).

## Findings while building the engine (2026-12-10)

- The adjudicator is the PyPI `diplomacy` 1.2.0 package (AGPL-3.0). The harness's copy differs only in bookkeeping, not in adjudication: a full 1901–1906 game replayed through our engine matches the harness's recorded board at all 23 phases.
- It has quirks that the adapter absorbs: `WAIVE` in a movement phase crashes it (the domain now refuses orders that don't fit the phase type before asking); it accepts a `WAIVE` without listing it; some of its error codes are misleading (`A ROM - VIE` reads as a convoy error). Every one is covered by a contract test.
- Contract changes: `ILLEGAL_ORDER` added as the fallback issue code; acts gain `beneficiary` and `outcome`, and lose `lost_centre` (`captured_centre` names the loser); a resolved order gains `implicit` (a unit that held because it had no order).
- The separation rules are enforced by `tests/test_architecture.py`: only `engine/adapters` imports `diplomacy`, the domain imports only itself and the standard library, only `engine/wiring.py` picks an adapter, and nothing outside the engine imports it.
- The engine's internal HTTP interface (`engine/http_app.py`) was built with the API service, its only caller. The API reaches it through `api/adapters/http_engine.py`; integration tests in `tests/integration/` run both services together and check every response against `docs/api/openapi.yaml`.
- The contract now lets any operation answer 400, 401, 403, 404, 409 or 502 as a Problem. `round`, `last_result` and a verdict's `code` may be null, and dislodged units carry `from` (the province the attack came from) instead of `by`.
- Architecture tests moved to `tests/test_architecture.py` and now cover the API too: `api/domain` is pure, only `api/wiring.py` picks adapters, the engine never imports the API, and the API holds no rule vocabulary (adjacency, convoy, supply centre, dislodge, coast). A wrong ROOT once made the tests scan nothing. A guard now fails if they scan too few files, and each rule was checked to fail on a planted violation.

## Open questions

- Negotiation: fixed rounds (parity with the harness) or a free window with a deadline? v1 does rounds; a free window is a setting to add later.
- Should a seat be told that another seat has finished its orders? v1: no, only that the stage has closed.
- Sealed notes: published only at game end, or also readable by the observer during the game (useful for the intent judge)? v1: readable by the observer at any time, by other seats never.

## Findings while building the agent layer (2026-12-10)

- `agents/domain` holds the policy and is pure (standard library only): a diary with compaction, a generic tool loop, a budget meter, and `SeatAgent`. The agent negotiates in each round, stores its orders through tools, reflects on each result and writes each diary entry as a sealed note, so the end-of-game reveal works through the API. It knows no rule: options come from `list_legal_orders`, and a refused set comes back with the reasons and suggestions from `check_orders`/`submit_orders`.
- Adapters: `agents/adapters/openrouter.py` (one model, one pinned provider, no fallback; retries on 429, 5xx, transport errors and empty replies, honouring Retry-After; one log line per attempt with its cost; budget cap checked before and after each call) and `agents/adapters/http_api.py` (/v1 with one seat's key). The prompts are text files in `agents/prompts/`.
- A model failure after its retries no longer means silent holds: the seat records the failure, marks itself ready, and the API's result shows it as `defaulted`.
- The Step 1 personas and ambitions are now a scenario (`scenarios/step1.py`) that the admin sends through the API when creating a game. Its ambition conditions are checked against the old `step1/ambitions.py` grading on 400 random boards.
- Concurrency bug found by the first threaded run: the API service and the engine both loaded a game, changed it and saved it back with nothing in between. Simultaneous ready marks or order submissions were lost, and the game stalled. Both now serialise changes per game: a lock per game in `GameService`, and `editing()` in the engine repository. Each fix has a test that failed first. One process per database file is assumed.
- SQLite runs with WAL and `synchronous=NORMAL` in both stores: commits went from ~9 ms to well under 1 ms, and a crash can lose only the last writes.
- Architecture tests now also cover the agent layer: a pure domain, adapters chosen only in its wiring, no import of `api` or `engine` (scenarios included), and no rule vocabulary in its code or prompts.
- Run: `python -m engine`, `python -m api` (admin key in `DIPLOMACYAI_ADMIN_KEY`), `python -m scenarios.new_game` (writes keys to `data/games/`, mode 600), then `python -m agents --game data/games/<id>.json --budget …`.
