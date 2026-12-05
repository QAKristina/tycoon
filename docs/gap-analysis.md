# Gap analysis: University Tycoon → HPC & AI Forum demo

*Written on 2026-12-05, before the forum upgrade began. Baseline commit: `0342fa0`.*

## 1. What exists today (and works)

Everything below was checked by reading the code and running it:

| Check | Result |
|---|---|
| `pytest` | **134 passed** (unit + API integration + persistence) |
| `ruff check`, `mypy` (strict, whole `app/`), `bandit` | all clean |
| `python -m scripts.simulate_balance --hours 1` | a greedy bot reaches Vice-Rector in 1 simulated hour; the run takes ~2 s |
| Browser (manual) | isometric world, buying, inspector, drawer, events, mobile layout all work |
| Ollama on this laptop | **not installed** (no binary, port 11434 closed). An RTX 2060 (6 GB) is available, which is enough for a 3B model |
| Cluster access | **none known**. All measured numbers in this repo come from this laptop: AMD Ryzen (Family 23 Model 96), 12 logical CPUs |

### Current architecture

```text
frontend/ (vanilla JS, canvas world.js)  ──fetch /api──►  app/api (FastAPI routes, thin)
                                                              │
                                                     app/game/services.py   load → engine → save,
                                                              │              locks, idempotency
                                                     app/game/engine.py     GameEngine facade (pure)
                                                              │
                                    app/game/* (catalog, economy, production, simulation, events,
                                                progression, achievements, commands, validation)
                                                              │
                                    app/domain (dataclasses, enums, errors, Protocols)
                                                              ▲
                                    app/infrastructure (SQLAlchemy tables, repository adapter,
                                                        unit of work, clock, RNG)
```

### Where the game rules live

They live **only in `app/game/`**, which is pure Python: no FastAPI, no SQLAlchemy and no I/O.
Randomness comes in through the `RandomSource` protocol, and time is passed as `now`.

* The route handlers (`app/api/routes/*.py`) are 1–3 lines each.
* The repository only converts between tables and dataclasses.
* The frontend only sends intents and displays the server snapshot. It interpolates the numbers
  between polls, but those values are never sent back.

So the "extract a pure engine" step is **mostly already done**. The task text suggests
`app/engine/`; the engine stays at `app/game/` to avoid a large rename with no behavioural
benefit. That reason is recorded here, as required.

### Is the server authoritative?

| Rule | Status | Where |
|---|---|---|
| Production computed from elapsed time, with an offline cap of 8 h | yes | `game/simulation.py` `Simulator.advance` |
| Purchase validation (rank, prerequisite, max level, affordability) | yes | `game/validation.py` (chain) |
| No negative balances | yes | `Wallet.pay` and the effect clamps in `events._apply` |
| Idempotency keys for purchases and event answers | yes | `processed_requests` table, `GameService._execute` |
| Click rate limiting | yes | token bucket in `ClickCommand` |
| Tile placement validated on the server | **n/a** | there is no free placement. Each building type has one fixed lot on the map (`world.js` `PLOTS`); buying adds copies or levels. The server validates *what* is bought. *Where* it goes is a fixed, deterministic layout, so `@auto` placement is trivially satisfied. Free placement would mean a new world model and is out of scope for 5 days. |

### Design patterns that are really present

These were checked against the code:

* **Factory**: `ItemFactory` in `game/catalog.py`.
* **Strategy**:
  * `ExponentialCost` / `FlatCost`.
  * `MilestoneProduction` / `LinearProduction` in `game/economy.py`.
* **Decorator**: `BoostedSource` in `game/production.py`.
* **Observer**:
  * `EventBus` in `game/observer.py`.
  * `ProgressionTracker` and `AchievementTracker` subscribe to it.
* **State**: `RankState` subclasses in `game/progression.py`.
* **Command + Template Method**: `Command.execute()` → `validate()` → `perform()` in
  `game/commands.py`.
* **Chain of Responsibility**: `game/validation.py`.
* **Composite**: `ResearchBranch` / `ResearchLeaf`.
* **Adapter / Repository**: `SqlAlchemyGameRepository`.
* **Facade**: `GameEngine`.
* **Builder**: `GameStateBuilder`.
* **Iterator** (generators): `time_slices`, `iter_history`, `newly_unlocked`.
* **Unit of Work**: `SqlAlchemyUnitOfWork`.

No claimed pattern turned out to be fake.

## 2. Gaps against the forum brief

Estimates are in focused working hours.

| # | Item | Verdict | Est. |
|---|---|---|---|
| 1 | Pure engine in `app/game/` | **Keep** (no rename, see above) | 0 |
| 2 | Determinism: event ids use `uuid4()`, so the same seed + commands ≠ the same state | **Refactor**: ids derived from player id + event counter; add a determinism test | 1 |
| 3 | `legal_actions(state)`, `apply(state, action)`, `advance(state, seconds)` agent API | **Add** on `GameEngine` (wraps the existing commands; one action-id vocabulary for AI and bots) | 2 |
| 4 | Headless speed (≈1,100 game-min/s at a 5 s step, slower late game because the bonus table is rebuilt every slice) | **Refactor**: build the bonus table once per `advance`; coarse step for headless runs | 1 |
| 5 | Happiness resource | **Drop**: no event or rule refers to it. Adding a 5th resource only for the demo would be an unused number. Every existing resource has a use: clicks → Budget → everything; KP → faculties and research; Reputation → students and ranks; Students → tuition, KP and ranks. | 0 |
| 6 | AI Rector: observation, `RolloutPlanner`, `PlannerRector`, Ollama provider, guard/timeout/fallback proxy, decision log, cadence | **Add** `app/ai/` | 8 |
| 7 | Advisor/Autopilot toggle, Rector's Diary, building highlight in the world | **Add** (frontend + `/api/ai/*`) | 4 |
| 8 | AI picks event responses | **Add** (event choices are legal actions) | incl. |
| 9 | Headless batch simulator `sim/`: bot strategies, executors (local process pool, SLURM array, optional MPI), merge | **Add** | 6 |
| 10 | Experiments: balance sweep before/after, Rector comparison, scaling benchmark, committed JSON in `hpc/results/` | **Add** (laptop hardware, labelled as such) | 4 |
| 11 | HPC Lab tab: charts + live mini-simulation | **Add** (hand-drawn SVG, because the CSP forbids CDNs) | 5 |
| 12 | Demo mode `?demo=1`: prepared save, server-side speed 1×/10×/100× (demo saves only), trigger event / start AI / reset, projector CSS, startup check | **Add** | 4 |
| 13 | Persistence of AI mode, demo speed and the decision diary | **Add** two new tables (`player_settings`, `ai_decisions`). `create_all` adds them to existing databases, so **old saves keep working without a migration** | 1 |
| 14 | Docs: `architecture.md`, `ai-and-hpc.md`, `demo-script.md`, README | **Add/Refactor** | 3 |
| 15 | CI: 100-game simulation smoke test; mypy over `sim/` | **Add** | 0.5 |
| 16 | Isometric renderer, art, content, humour | **Keep** (only additive changes: AI highlight pulse, demo HUD scale) | – |
| 17 | Split screen human vs AI (Tier 2) | **Add if time allows** | 4 |
| 18 | Hosted LLM provider, AI Event Director (Tier 2) | **Defer** | – |
| 19 | Real cluster run (Tier 2) | **Cannot do** without access. SLURM scripts will be shipped as "cluster-ready, not yet run on a cluster" | – |
| 20 | LLM Rector evaluation | **Blocked** until Ollama is installed on the demo laptop. The code path and mocked tests will exist; no results will be invented | – |

Total Tier 1: about 40 h, which is feasible in the 5-day window. Each step is committed separately
with the tests green.

## 3. Status after implementation (2026-12-05)

| Tier 1 item | Status |
|---|---|
| Gap analysis | ✅ this file |
| Engine: determinism, agent API, speed | ✅ `legal_actions` / `apply` / `advance`, seeded RNG, determinism tests |
| Server-authoritative rules | ✅ unchanged and still tested; AI actions use the same path |
| AI Rector: planner, Advisor/Autopilot, diary | ✅ `app/ai/`, `frontend/js/rector.js` |
| Local Ollama provider + fallback | ✅ code and mocked tests. ⚠️ Not tried with a real model: Ollama is not installed on the dev laptop |
| Batch simulator, balance sweep, Rector comparison, scaling | ✅ `sim/`, `hpc/results/` (laptop measurements, labelled as such) |
| HPC Lab tab + live mini-simulation | ✅ `frontend/js/hpclab.js` |
| Demo mode | ✅ `?demo=1` |
| Demo script | ✅ `docs/demo-script.md` |

Kept simple on purpose: no split-screen race, no AI Event Director, no hosted LLM, no cluster run
(all Tier 2). The headless engine does about 7.5 game-hours per second per core for a greedy bot
with a 30 s step, which is roughly 450 game-minutes per second. The original target of
"thousands" is only reached in parallel (28 game-hours/s on 8 workers). The planner bot is about
100× more expensive per decision (~40 ms).

**Before the forum:** install Ollama on the demo laptop, `ollama pull llama3.2:3b`, try
`TYCOON_AI_PROVIDER=ollama`, and optionally run `python -m sim run --strategies llm-rector
--seeds 0-19` to get the first real LLM Rector numbers.
