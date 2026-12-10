# ADR-002: Deterministic court AI; the LLM as posture, voice and ear

Status: accepted · 2026-12-10 · milestones 1–5 done (contract, engine, court AI, human client, voice and ear) · replaces the LLM-plays-everything agent of ADR-001 step 4

## Context

ADR-001 rebuilt the harness into three services (rules engine, API, agent layer). The agent layer kept the Step 0/1 habit of letting the LLM do everything: strategy, orders, memory and letters, through tool loops.

The step 5 game (DeepSeek V3.2, 2026-12-10) worked mechanically but showed the limits of that approach:

- 1,665 model calls and 8.8M input tokens per game (445 calls and 1.9M tokens in the old harness). DeepSeek used one tool per reply, so every letter and every check cost a round trip that resent the whole conversation.
- The game depends on a paid API: the second game was lost when the OpenRouter credit ran out.
- It can't be self-hosted. An RTX 5070 (12 GB) runs 7–14B models, which are weak at long-range strategy and multi-step tool use.
- What the LLM did well was language: letters in character, reading intentions, judgement at turning points. What it did badly is what code does better: legal and coherent orders, remembering promises, staying consistent for six years.

The brief already asked for the split this ADR adopts. Pillar 3: the engine decides, the LLMs interpret. Pillar 7: the LLM is used only where language or intention are irreducible. Agents: "the LLM sets a posture; a deterministic AI translates it into orders."

## Decisions

### 1. The LLM sets posture, writes and reads. Nothing else.

| Role | When | Input → output (schema-constrained) |
|---|---|---|
| Posture | each winter, and on big events (betrayal, lost centre, new offer from a human) | ledger summary, board summary, persona → `{stance per ruler, targets, keep or break each open promise, one line of intent}` |
| Voice | each letter a seat sends | structured proposal or answer, persona, recipient's standing → letter text |
| Ear | each free-text letter written by a human | text → structured proposals and answers (or "none") |
| Narrator (later) | per seat, per phase | facts the seat learned → subjective chronicle |

It never chooses orders, never holds memory, and never runs the negotiation logic. Every output follows a JSON schema enforced by the server. **The game is fully playable with the LLM switched off**: posture falls back to rules and the voice to templates. That keeps tests fast and free, and makes the LLM's contribution measurable.

### 2. Each AI seat is a deterministic court AI

Inside the agent layer, `agents/domain` holds pure code with no LLM:

- **Personality as numbers**, taken from the scenario's characters: risk, grudge half-life, word (how readily a promise is broken), ambition weights, and the state's interests as province weights.
- **Memory as facts**: a trust ledger per ruler, built from promise verdicts (decision 4) and acts (attacks, support given, centres taken), with grudges that decay at the personality's rate, plus the oaths in force. Nothing to compact and nothing to forget.
- **Diplomacy logic**: which proposals to make, accept, refuse or counter, given posture, trust and personality.
- **Strategy**: posture to orders. Each unit gets a task (defend a threatened centre, take a target, support an ally, honour or betray a promise). Supports are coordinated, and a few candidate order sets are compared with the what-if endpoint (decision 5) against the most likely orders of the others.

The strategy holds no adjudication rule. It uses the API's legal orders, the map description and what-if results. The aim is play that is **in character and readable**, not strong: a human should be able to tell cautious Venice from opportunist Milan. Strength comes later.

### 3. Structured diplomacy between seats

A message gains an optional typed `content` alongside its `text`. Vocabulary v0, aligned with the promise kinds the Step 0 checker already verifies:

- **Proposals**, each holding terms for one or more phases. Terms are commitments by either side:
  - move, support move, support hold, hold
  - keep out of provinces
  - non-aggression
  - alliance against a ruler
  - vassal oath and its release
- **Answers**: accept, refuse, or counter (a new proposal referring to the earlier one).
- **Statements**: a threat ("if you enter X, I will …") and a claim about intent. Lies are allowed in both.

AI seats read `content`. The text comes from the voice, or from a template when the LLM is off. A human seat composes proposals with a builder in the client, writes free text (the ear turns it into `content`), or both. An accepted proposal becomes a set of **commitments**. Nothing enforces them (pillar 2).

### 4. The engine judges commitments

Whether a commitment was kept depends on order semantics (did that unit enter that province?), which is rule knowledge. So the Step 0 checker's logic moves into the engine domain and is tested against its existing cases. After each adjudication, the API sends the phase's commitments to the engine and records the verdicts (kept, broken, botched) as facts. Those facts are visible only to the parties to the commitment, and to observers. They feed every seat's trust ledger.

### 5. What-if adjudication

The engine gets `simulate(orders for every seat)`, which returns the outcome without changing the game. The API exposes it to seats (`POST /games/{id}/orders/simulate`). The board is public in v1, so this leaks nothing; with fog of war it will run on the seat's own view.

### 6. The human seat comes first (Step 2)

A minimal web client for one seat, a static page in `client/` that talks only to `/v1` with the seat key:

- the board, as a list at first and a map later
- incoming letters, with each proposal's structure shown
- a proposal builder and free text
- order selection from the API's legal orders, with check and ready
- live events

The other six seats are court AIs. The aim is a game you can sit down and play.

### 7. Models

- The LLM runs locally through Ollama (already installed), behind an OpenAI-compatible adapter. The OpenRouter adapter is kept for comparisons.
- Candidate models are 7–9B, chosen by a short benchmark on the voice, ear and posture tasks. Fixed seeds and temperature make games reproducible.
- About 100–200 short calls per game are expected.

## Order of work (each test-first)

1. **Contract:** message `content` (proposals, answers, statements); commitment verdicts; `orders/simulate`.
2. **Engine:** simulate; commitment judging (the checker's cases ported as tests).
3. **Court AI v0, no LLM:**
   - personality numbers from the Step 1 characters, trust ledger
   - rule-based posture, diplomacy and strategy v0
   - template letters

   Done when a 7-AI game runs to 1906 in the test suite in seconds, and the Step 1 report runs on it.
4. **Human client v0:** one human seat against six court AIs, playable end to end.
5. **Voice and ear** on a local model; benchmark 2–3 candidates.
6. **Posture** on the local model, compared with rule-based posture in AI-only games.
7. Then playtests, the narrator, and Step 3 (Italy map).

## Consequences

- The LLM agent of ADR-001 step 4 is retired once the court AI plays full games: tool loops, the diary as memory, the LLM choosing orders. The model adapters and the stance idea carry over.
- Kept: the engine, the API, scenarios, ambition grading, the exporter and the reports. The promise checker moves into the engine.
- Step 5's parity check is closed with one valid game. Its findings (call volume, promise behaviour) are the reason for this ADR, and the old DeepSeek runs remain the reference for "LLM plays everything".
- The hardest new part is the strategy. It is allowed to be simple and characterful first.
- The API grows (message content, simulate, verdicts), but the separation holds: rules in the engine, the conversation in the API, character and decisions in the agents, language in the LLM.

## Open questions

- The personality scale: which numbers, in what ranges, and how each maps to a decision. To settle with the first court AI tests.
- Client technology: plain HTML and JavaScript (no build step). Settled in milestone 4: the API serves the page at `/play/`, so no CORS.
- How a human's free-text promise that the ear misreads gets corrected. Settled in milestone 5: the court that agrees restates the terms as its own structured proposal, and only the human's Accept makes them bind. A misreading is seen, and refused, before it binds.

## Progress

- **Milestones 1 and 2 (2026-12-10).**
  - **Contract:** `MessageContent` (proposal, answer, threat, intent) built from `Term`s; `Commitment` with verdicts; `GET /commitments`; `POST /orders/simulate`; events `commitment_made` and `commitment_judged`.
  - **Engine:** `engine/domain/commitments.py` judges a term against a power's resolved orders. It is the Step 0 checker ported with its cases, minus "botched", since an invalid order can no longer be stored. `RulesEngine` keeps a record per resolved phase (board at the start, orders with default holds) and offers `judge` and `simulate`. Simulate ignores orders already stored, since they are private.
  - **API:** `api/domain/diplomacy.py` checks that content is coherent (a proposal binds only its parties; threats and intents are statements) and turns an acceptance into commitments. Only a recipient can answer, once, before the proposal expires. After each movement phase, the service asks the engine for verdicts on the commitments covering it (alliances and oaths are recorded only) and tells both parties.
  - **Test:** an end-to-end test, with every response checked against the contract, plays a proposal, an acceptance, a betrayal and its verdict.
- **Milestone 3 (2026-12-10): court AI v0, no LLM.**
  - **Placement:** a new top-level package, `court/`. It is the layer that knows the game, so it sits apart from the LLM layer (`agents/`), which stays free of game rules. Architecture tests enforce this:
    - the court domain uses only the standard library
    - the court never imports the engine
    - neither layer imports the other
  - **Domain:**
    - `Personality`: risk, word, aggression, grudge half-life, target provinces
    - `Ledger`: trust from verdicts and acts only, fading at the ruler's own rate
    - `Geography`: the map as data, from the API
    - `strategy`: greedy, valued orders bound by obligations drawn from the court's own commitments; breaking its word costs `3 × word²`
    - `diplomacy`: offers mutual non-aggression to neighbours it doesn't mean to attack (a liar offers anyway); refuses hostile courts and, if honest, any proposal that costs its plan
    - `letters`: templates, with tone following aggression
  - **Data:** the Step 1 rulers as numbers live in `scenarios/courts.py`.
  - **Result:** seven courts play the Step 1 scenario to 1906 on the real stack in about 13 s, and the run is reproducible. Choices don't depend on the order the API lists orders in, which varies between processes. Italy (word 0.3) is the only court that breaks promises; honest courts break none. The map moves (Russia 8 centres, Turkey 1), and the Step 1 report runs on the export.
  - **Speed:** the engine keeps games loaded between calls; reads take the game's lock, as edits do, and a failed edit is dropped. Possible orders are computed once per phase. A full game went from 22 s to 13 s; the rest is test-client overhead.
  - **Open:**
    - the personality numbers and weights are a first guess, checked only by the integration test's coarse claims
    - threats and intents are not used yet
    - the acts endpoint's cursor is wrong when filtered by `by` or `against` (pre-existing); the court doesn't filter
- **Milestone 4 (2026-12-10): human client v0.**
  - **Page:** `client/` is a static page (HTML, CSS, one script, no build step) that talks only to `/v1` with the seat key, which it takes from the URL fragment. It shows:
    - your court: briefing, secret ambition and grade, the board, your promises with their verdicts
    - letters, with each proposal's terms in words and Accept/Refuse buttons
    - a proposal builder alongside free text
    - orders chosen from the API's legal orders, with check, what-if and submit
    - the last phase's outcomes and a chronicle of events, by long-poll (a browser's `EventSource` cannot send the key)

    Text from other seats is inserted as text, never as HTML.
  - **Running it:** with `--client`, the API serves the page at `/play/`. `python -m court` plays every seat except the human ones. `./play.sh [SEAT] [END_YEAR]` starts everything and prints the link.
  - **Tests:**
    - every API call in the page must be an operation of the contract (a planted wrong path is caught)
    - the page never talks to the engine
    - a scripted human plays Italy against six courts through the same endpoints, and Austria answers its proposal
    - a live smoke run on real ports: a human proposal answered, a what-if, a phase resolved, four promises judged
  - **Map:** the real map of Europe, from the `diplomacy` package's `standard.svg` (jDip, GPL; the package is AGPLv3+).
    - The engine's adapter, the only code that touches the package, turns the file into data: province shapes as absolute paths (old sea names such as GOL resolved by the package's aliases), unit spots including coasts, centre spots and labels, all in one coordinate space.
    - The engine serves it at `/internal/v1/maps/{id}/image` (read once per map), and the API at `GET /v1/maps/{id}/image` (contract: `MapImage`).
    - The page tints provinces by the owner of their centre and draws units, centres and orders as arrows: moves solid, supports dashed, holds as rings, failures in red. You can show your draft or the last phase for everyone.
    - To order: click a unit, the places it can reach (from the API's legal orders) light up, click one. Clicking the unit again holds; in winter, clicking a home centre cycles the builds.

    The briefing's Markdown is rendered as elements, never as HTML. Engine tests check that every province has a shape and a unit spot (coasts too), that every centre has a spot, and that shapes and spots share one space.
  - **Launcher:** `./play.sh resume GAME_ID` carries on a game; it refuses to start when the ports are already in use.
  - **Browser test (2026-12-10):** played by hand in a real browser; it works.
- **Milestone 5 (2026-12-10): voice and ear on a local model.**
  - **Placement:**
    - `agents/domain/language.py` holds `Voice` (gist → letter) and `Ear` (free text → proposal terms, or none), behind a `JsonModel` port.
    - `agents/adapters/ollama.py` implements the port with Ollama's native `/api/chat`: JSON schema in `format`, thinking off, seed 7, temperature 0. The native API is used rather than the OpenAI-compatible one (decision 7) because it takes the schema, the seed and `think: false`.
    - The court has `Voice` and `Ear` ports (`court/ports.py`) and never imports the LLM layer.
    - A new top-level package, `play/`, is the only code that joins the two layers. Architecture tests enforce this: `play` is an API client, nothing imports it, and each layer's own wiring picks its adapters.
  - **Voice:**
    - The court decides; the voice only rewrites the court's template (the gist) in character. Its input is the gist, the names of the places it uses, the ruler's standing toward the recipient, and a persona.
    - The persona is the briefing's character, interests and oaths sections. The secret ambition is never passed.
    - Answers carry an explicit "accepts/refuses the proposal they sent, and offers nothing new", because a bare "No." let the model invent a claim.
    - Placeholder and closing lines are stripped.
    - When the model fails, the template is sent: the game plays the same with the model off.
  - **Ear:**
    - The ear reads free-text letters sent to one court alone, in the current phase, with no reply yet. Each is read once, also across restarts.
    - The schema is built per call: `by` is one of the two writers, places and seats come from this game. Fields a term type doesn't use are dropped.
    - The court then checks the terms against its map (`well_formed`) and decides with its usual rules (`consider_letter`):
      - agree: restate the terms as its own proposal, for the human to seal
      - refuse: in words only
      - nothing proposed: acknowledge
  - **Benchmark** (`python -m play.bench`, report in `docs/bench/voice-ear.md`):
    - Ear: 16 letters (including a flowery one, one with ids, one in French, a threat and plain chit-chat), scored by exact term sets.
    - Voice: 6 court contents, each read back by the same model's ear (round trip).
    - Results:
      - qwen2.5:14b: ear 13/16, recall 84%, precision 100%; voice round trip 5/6; 6.3 s per read and 3.3 s per letter (median)
      - qwen2.5:7b, llama3.1:8b and qwen3:8b: ear 7–9/16 with 67–74% precision
    - qwen2.5:14b is the default in `./play.sh`. `MODEL=... ./play.sh` picks another, and `MODEL=off` uses no model. gemma3:12b needs a newer Ollama than the 0.23.2 installed and was not tested.
  - **Tests:**
    - the language domain against a scripted model
    - the adapter against a mocked Ollama
    - the court's letter handling
    - end to end on the real stack with a scripted voice and ear: a free-text deal is restated, binds only once sealed, and is read once; chit-chat is acknowledged; the persona holds no ambition; a failing voice falls back to templates
  - **Live smoke run** (real ports, qwen2.5:14b): Italy's free-text deal to Austria was restated with the right two terms in character, the seal made both commitments, and France acknowledged a chit-chat letter. 7 calls, no failure.
  - **Open:**
    - The ear's misses are dropped terms, never invented ones. Flowery letters lose their keep-outs, the French letter loses the reader's half, and a two-sided alliance comes back one-sided.
    - Seven courts share one Ollama queue: the median call took 21 s in the live run. Fine for negotiation rounds, slow for many letters.
    - A closing word ("Regards.") at the end of a line is not stripped.
    - Free text sent to several seats, or to all, is not read.
- **Seasons instead of negotiation rounds (2026-12-10).**
  - **Why:** in a played game, the six courts were ready within a second of each stage opening, and every stage then waited for the human. Three ready clicks per season (two rounds and orders), two of them closing nearly empty rounds, made the waiting.
  - **Rule:** with `negotiation_rounds: 0` a phase is one stage. Seats send letters and orders together, say ready once, and the phase resolves when all are ready. `./play.sh` creates these games. Rounds are still available for parity runs with the Step 0/1 harness.
  - **API:**
    - Accepting a proposal in a season takes both parties out of the ready set, because their orders may predate the deal. In round mode nothing changes, since orders come after the talks.
    - `GET /games/{id}` lists the ready seats, and a public `seat_ready` event wakes seats waiting on one.
  - **Court:**
    - It answers mail whenever it arrives and makes its offers once per movement season.
    - It re-plans its orders whenever the deals covering the season change.
    - It says ready once each of its offers is answered or its recipient is ready, so a court never waits on a human who has already said ready.
  - **Voice for people only:** courts read each other's content, never the prose, so the voice writes only letters to human seats (`voice_to`). In the live run this took the model from 53 calls to 5 per year.
  - **Client:** shows "Spring 1906", "Autumn 1906 retreats" and "Winter 1906 builds", accepts and refuses proposals during the season, labels the button "Ready: end Spring 1906", and lists who it is waiting for.
  - **Tests:**
    - the clock's `unready`
    - service tests for seasons: one stage, the ready list, the event, and the reopening on accept only
    - end to end: courts play seasons to the end, every offer is answered within its season, deals are judged, a free-text deal is sealed within the season and Austria re-plans and keeps it, and the voice writes only to the human
  - **Live run** (real ports, qwen2.5:14b, scripted Italy):
    - The next season opened 0.0–0.1 s after Italy said ready.
    - The courts were ready 44 s into Spring 1901, mostly loading the model, and 8 s into Autumn.
    - 5 model calls, none failed.
  - **Not tested:** the client changes in a real browser (no JavaScript runtime here).
- **Milestone 6: posture on the local model (2026-12-10).**
  - **Posture** (`court/domain/posture.py`) sits between the ledger and the decisions:
    - a stance toward each ruler
    - up to four target places for the year
    - keep or break for each open promise
    - an intent in a sentence
  - **Rules posture:** with no counsel, or when the counsel fails, the posture is the ledger and the character, and the court plays exactly as before.
  - **When:** a court takes counsel at the start, each winter, and on an alarm, never twice in one season. Alarms are a promise to it broken, a centre lost, and a new offer from a person.
  - **The court holds the model:**
    - a stance moves at most two levels from what the ledger says
    - targets are real places the court does not already hold
    - only promises the court actually made can be broken
    - the intent is cut to 300 characters
  - **What the posture changes:**
    - Proposals, answers and the reading of free text use the judged stances.
    - Targets weigh on the orders.
    - A promise marked "break" no longer binds the orders.
    - A new posture makes the court plan its season again.
  - **Reveal:** each model posture is sealed in the court's journal (note kind `intent`), revealed at the end.
  - **Counsel:**
    - `agents/domain/counsel.py` reads the whole briefing, the secret ambition included. Nothing it writes reaches a letter.
    - The prompt (`agents/prompts/posture.txt`) holds no game rule.
  - **Running it:** `./play.sh` uses the model posture by default. `POSTURE=rules` keeps the model for letters only.
  - **API:** `PUT /orders` and `POST /ready` take an optional `phase`, refused with 409 once that phase is over. The first comparison showed courts in threads submitting orders planned for a season that had already ended. Courts now send it and plan again on a 409.
  - **Tests:**
    - the posture domain: bounds, the rules posture, targets drawing armies, a broken promise unbinding the orders
    - the counsel's schema
    - end to end with a scripted counsel: when counsel is taken, Turkey accepting an alliance its ledger alone would refuse, the sealed notes, a failing counsel falling back to rules
    - the phase guard in the service and in the adapter
  - **Comparison** (`docs/bench/posture.md`, qwen2.5:14b, seven courts to 1904):
    - Model courts refuse a third of their offers (rules: 7 of 135), make half as many, and fight across 11 pairs of rulers instead of 6.
    - Stances follow deeds over the years.
    - No promise was broken.
    - 28 calls, none failed, after two fixes from the first run: targets that were the court's own centres, and timeouts in the winter queue.
  - **Open:**
    - The median counsel call waits 76 s. Seven courts take counsel at once in winter, and one GPU serves them in turn. In a game with a person, that is about 2 minutes of waiting each winter.
    - Plans repeat word for word from year to year.
    - Not yet played by a person.
