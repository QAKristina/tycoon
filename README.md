# 🎓 University Tycoon: UDG Edition

> **Start with one student. End with an educational empire.**

A browser idle/clicker tycoon game about turning a one-classroom university into a thriving,
successful educational empire. Approve paperwork, build classrooms and coffee machines, hire
professors, open faculties, survive random university crises and climb the career ladder from
*Student Representative* to *University Emperor*.

Built for the **Advanced Programming** course as a showcase of clean Python architecture:
FastAPI + SQLAlchemy backend, a server-authoritative game engine, vanilla JS frontend,
design patterns used where they actually help, and a full quality toolchain.

> *A fan-made student project. Not affiliated with or endorsed by the University of Donja Gorica.
> All numbers, people and events are fictional.*

**Forum edition (3rd HPC & AI Forum, December 2026):** the game is also a playful *digital twin*
of a fictional university:

* An **AI Rector** reads the game state as JSON and runs the university by itself (Advisor or
  Autopilot). It uses a rollout planner and an optional local language model through Ollama.
* An **HPC Lab** plays thousands of university futures in parallel. It compares
  decision-makers and balances the economy.
* There is one engine for all three. See [docs/ai-and-hpc.md](docs/ai-and-hpc.md),
  [docs/demo-script.md](docs/demo-script.md), [docs/architecture.md](docs/architecture.md) and
  [docs/gap-analysis.md](docs/gap-analysis.md).

---

## Quick start

### Local (Python 3.12+)

```powershell
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Open <http://localhost:8000>. Your progress is stored in `data/university_tycoon.db`
(SQLite) and survives restarts. API docs: <http://localhost:8000/docs>.

**Forum demo:** open <http://localhost:8000/?demo=1>. It loads a busy prepared campus with a demo
bar: 1×/10×/100× speed (enforced on the server, demo saves only), *Trigger event*, *Start AI
Rector* and *Reset demo*. Demo saves live in the browser tab only and never replace your own
save. `GET /api/status` (and a log line at startup) reports the active AI brain, whether Ollama
is reachable and which HPC results are loaded.

### Economy: levels and balance profiles

Buildings, staff and faculties have **levels**. Level L→L+1 costs `base × growth^L`; bulk
buys charge the exact geometric sum. Output is `base × level × 2^milestones`, with milestones
at levels 10, 25, 50, 100… Two balance profiles exist:

| Profile | What it is |
|---|---|
| `balance_v1` | The original economy, pinned by characterization tests (`pytest -m balance_v1`). |
| `balance_v2` | Staff upkeep (salary per level), happiness (coffee up, crises down; multiplies KP and attraction), tuned mid- and late-game pacing. |

All numbers live in `app/game/catalog_data.py` (v1) and the documented overrides in
`app/game/profiles.py` (v2). Choose a profile with `TYCOON_BALANCE_PROFILE`. Old saves migrate
automatically (`x23` becomes `Lvl 23`, see `app/game/migrations.py`). Compare the profiles:

```powershell
python -m sim economy --seeds 200 --planner-seeds 60   # -> hpc/results/economy_v1_v2.json
```

The results are in [docs/economy-v2-report.md](docs/economy-v2-report.md); the audit is in
[docs/economy-audit.md](docs/economy-audit.md).

### AI Rector with a local language model (optional)

The default brain is the **rollout planner**. It is offline, free and deterministic. To let a
small open-weights model write the decisions:

```powershell
ollama pull llama3.2:3b          # any 3-8B instruct model works; a GPU helps
$env:TYCOON_AI_PROVIDER = "ollama"
uvicorn app.main:app
```

If Ollama is down or slower than `TYCOON_AI_TIMEOUT` (10 s), the game falls back to the
planner automatically and shows an "offline brain" badge. A hosted LLM provider is **not**
implemented. If you add one, read the key from an environment variable only and set a hard
spending limit with the provider.

### HPC: batch simulations

```powershell
python -m sim rector  --seeds 30   # who is the better Rector? -> hpc/results/rector_comparison.json
python -m sim balance --seeds 30   # balance sweep before/after -> hpc/results/balance_sweep.json
python -m sim scaling --runs 48    # speed-up vs workers        -> hpc/results/scaling.json
python -m sim run --strategies random,rollout-planner --seeds 0-99 --out runs.jsonl
python -m sim run --strategies llm-rector --seeds 0-19            # needs Ollama
```

On a SLURM cluster, `sbatch hpc/slurm/sweep.sbatch` runs a job array, with each task taking a
slice of the seeds. Then `bash hpc/slurm/merge.sh` combines the slices. The MPI executor needs
`pip install -e ".[hpc]"`. All result files record the hardware, worker or node count, wall time,
number of runs and git commit. The committed results were measured on a laptop and are labelled
as such.

### Docker

```powershell
docker compose up --build                       # the game (planner brain)
$env:TYCOON_AI_PROVIDER = "ollama"; docker compose --profile ollama up --build   # + Ollama
docker compose exec ollama ollama pull llama3.2:3b
```

The database lives in the `tycoon-data` volume. The Ollama service runs on the CPU by default.
For an NVIDIA GPU, uncomment the `deploy.resources` block in `docker-compose.yml` (this needs
the NVIDIA Container Toolkit).

### Quality checks

```powershell
pytest --cov=app --cov=sim       # ~200 unit & integration tests
ruff check . ; ruff format --check .
mypy                             # strict mode
bandit -c pyproject.toml -r app  # static security analysis
pip-audit                        # known-vulnerable dependencies
pre-commit install               # run the checks on every commit
python -m sim run --strategies greedy-cheapest,random --seeds 50 --hours 2   # simulation smoke test
```

GitHub Actions (`.github/workflows/ci.yml`) runs all of the above on Python 3.12 and 3.13,
including a 100-game simulation smoke test, and builds and smoke-tests the Docker image.

### Configuration

Environment variables (or a `.env` file), all prefixed with `TYCOON_`:

| Variable | Default | Meaning |
|---|---|---|
| `TYCOON_DATABASE_URL` | `sqlite:///./data/university_tycoon.db` | SQLAlchemy URL |
| `TYCOON_OFFLINE_CAP_HOURS` | `8` | Max offline production |
| `TYCOON_TICK_SECONDS` | `1.0` | Simulation slice length |
| `TYCOON_EVENT_MIN_INTERVAL` / `_MAX_INTERVAL` | `45` / `110` | Seconds between random events |
| `TYCOON_MAX_CLICKS_PER_SECOND` | `20` | Anti auto-clicker limit |
| `TYCOON_RANDOM_SEED` | none | Make events reproducible |

---

## How to play

| Resource | Where it comes from | What it is for |
|---|---|---|
| 💶 **Budget** | Clicking, tuition (per student), offices, exam factories | Buying almost everything |
| 🧠 **Knowledge Points** | Staff, students, classrooms, labs | Faculties and research |
| ⭐ **Reputation** | Lecturers, professors, libraries, Arts… | Attracts new students, needed for promotions |
| 🎒 **Students** | Attracted by reputation, limited by **seats** | Pay tuition and produce knowledge |

* The game is played on an **isometric campus map** (drawn on a `<canvas>` by
  `frontend/js/world.js`): drag to look around, scroll/pinch to zoom, click a building or an
  empty lot to build or upgrade it. Buildings grow taller at milestones, students and staff
  walk the paths, and a red balloon over the main hall means a crisis is waiting.
* **Click** the main hall or *"Approve Another Administrative Document"* to earn money
  (batched, rate-limited).
* **Campus** – buildings. Output **doubles** at 10, 25, 50, 100… copies.
* **Staff** – people producing knowledge and money (and vulnerable to staff disasters).
* **Faculties** – FIST, Economics, Applied Sciences, Arts, International Relations; 5 levels
  each with university-wide bonuses (cost Budget **and** Knowledge).
* **Research** – one-time upgrades in five branches (Administration, Caffeine, Teaching,
  Technology, Marketing); each step requires the previous one.
* **Events** – every ~1-2 minutes something happens: a network outage, a student council request,
  an accreditation visit, an AI-assisted research paper… Many offer choices
  with real costs and consequences; ignoring them applies the (usually bad) default.
* **Ranks** – Student Representative → Department Coordinator → Dean → Vice-Rector → Rector →
  University Emperor. Each promotion boosts production and click power and unlocks new
  buildings, staff, faculties and research.
* **Achievements** – 22 of them; each gives **+1 %** to all production.
* Offline? The university keeps working for up to 8 hours.

---

## Architecture

A **modular monolith** with four layers. Dependencies point inwards: the game engine knows
nothing about HTTP or databases.

```text
frontend/ (HTML/CSS/JS)  ──fetch──►  app/api        FastAPI routes + Pydantic schemas (thin)
                                         │
                                         ▼
                                     app/game/services.py   use cases: load → act → save,
                                         │                  locking, idempotency, transactions
                                         ▼
                                     app/game/engine.py     GameEngine facade (pure, no I/O)
                                         │  production · simulation · events · progression
                                         ▼  achievements · commands · validation
                                     app/domain             dataclasses, enums, errors, Protocols
                                         ▲
                                     app/infrastructure     SQLAlchemy tables, repository
                                                            adapter, unit of work, clock, RNG
```

```text
app/
├── main.py                    app factory, error mapping, security headers, static frontend
├── api/routes/, api/schemas/  HTTP layer only
├── core/config.py             pydantic-settings (TYCOON_* env vars)
├── core/dependencies.py       composition root + FastAPI Depends
├── domain/                    models.py, values.py, enums.py, errors.py, interfaces.py
├── game/
│   ├── catalog.py / catalog_data.py      item classes, factory, research tree + content
│   ├── economy.py                         cost & production strategies
│   ├── production.py                      bonus table, sources, decorators, calculator
│   ├── simulation.py                      elapsed-time integration, offline cap
│   ├── events.py / event_data.py          event engine + the actual events
│   ├── progression.py                     rank states
│   ├── achievements.py                    decorator-registered achievements
│   ├── commands.py / validation.py        player actions + validation chain
│   ├── engine.py / services.py            facade + application service
│   └── snapshot.py                        read model sent to the browser
└── infrastructure/            database.py, unit_of_work.py, repositories/, system.py
```

### Main domain entities

* **GameState** (aggregate root, one per university/player) owns a **Wallet** (budget,
  knowledge, reputation, students), owned **items** (`item_id → level`), unlocked
  **achievements**, active **Modifiers** (temporary effects), the **EventRecord** log,
  **Stats**, current **RankId**, `last_tick_at` and a `version` for optimistic locking.
* **CatalogItem** (`Building`, `StaffMember`, `Faculty`, `ResearchUpgrade`) – immutable
  definitions with cost, production, seats, click power and **BonusSpec**s.
* **EventDefinition** → **EventChoice** → **Effect** – what can happen and its consequences.
* **RankState** – one class per rank. **Achievement** – id + predicate.

Database tables: `players`, `player_items`, `player_achievements`, `active_modifiers`,
`event_log`, `processed_requests`. The `players` table already supports many players and a
leaderboard (`GET /api/leaderboard`).

### Design patterns (and where they really are)

The full list, with file, class and the reason for each pattern, is in
[docs/architecture.md](docs/architecture.md). In short:

* **Facade**: `GameEngine`.
* **Command + Template Method**: player, AI and bot actions.
* **Chain of Responsibility**: purchase validation.
* **Strategy**: cost and production formulas, Rector providers, bot strategies, executors.
* **Proxy**: `GuardedRector` around the language model.
* **Decorator**: timed event effects.
* **Observer**: promotions and achievements.
* **State**: ranks.
* **Factory**: catalogue items.
* **Composite**: the research tree.
* **Builder**: new games and the demo campus.
* **Adapter / Repository** and **Unit of Work**: persistence.
* **Iterator** (generators): time slices and streamed simulation results.

The Singleton pattern is deliberately *not* used.

Other course topics: type hints everywhere (mypy `strict`), dataclasses (`frozen`, `slots`),
`Protocol` and `ABC`, dependency injection (constructor injection + FastAPI `Depends`),
decorators (`@ACHIEVEMENTS.register`, `@ItemFactory.register`, `@contextmanager`),
context managers (unit of work, per-player lock), generators, composition over inheritance
(the engine is composed of collaborators).

### Server authority & anti-cheat

* The browser only sends **intents** (`{"item_id": "library", "quantity": 1}`) – never money,
  production or results. Unknown JSON fields are ignored.
* Production is integrated on the server from `last_tick_at` to *now*, in slices so that
  expiring event effects and growing student numbers are accounted for exactly. Offline
  production is capped (8 h by default).
* Purchases are validated by the chain of responsibility; the wallet refuses to go negative.
* Clicks are batched by the browser and limited by a server-side **token bucket**
  (20 clicks/s sustained).
* Purchases and event responses carry a **request id**; repeated ids are rejected (409),
  so a double click or a network retry cannot buy twice.
* Per-player locks + optimistic locking (`version` column) prevent lost updates.
* A failed action still saves the elapsed time, so failing requests cannot re-roll events.
* Strict Content-Security-Policy, `nosniff`, `DENY` framing; all user text is escaped.

### Balancing

`python -m sim balance` plays the real engine with bots across many seeds and balance variants.
The committed sweep led to one change: the International Campus now costs €900k instead of
€1.5M, which shortens the Vice-Rector → Rector plateau. With 30 seeds per bot (and a simulated
intern clicking twice per second), the median bot reaches Dean in 12–22 game-minutes and Rector
in 84–109. Tune the numbers in `game/catalog_data.py`, `game/balance.py` and
`game/progression.py`. The older single-bot script `scripts/simulate_balance.py` still works.

### Possible extensions

User accounts + authentication (the `X-Player-Id` header is a bearer-style id, fine for a
single-player MVP), a prestige/"new semester" reset, WebSocket push instead of polling,
PostgreSQL via `TYCOON_DATABASE_URL`, and Alembic migrations.
