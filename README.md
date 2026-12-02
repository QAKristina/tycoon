# 🎓 University Tycoon: UDG Edition

> **Start with one student. End with an educational empire.**

A browser idle/clicker tycoon game about turning a one-classroom university into an absurdly
successful educational empire. Approve paperwork, build classrooms and coffee machines, hire
professors, open faculties, survive random university crises and climb the career ladder from
*Student Representative* to *University Emperor*.

Built for the **Advanced Programming** course as a showcase of clean Python architecture:
FastAPI + SQLAlchemy backend, a server-authoritative game engine, vanilla JS frontend,
design patterns used where they actually help, and a full quality toolchain.

> *A fan-made parody. Not affiliated with or endorsed by the University of Donja Gorica.
> All numbers, people and events are fictional.*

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

### Docker

```powershell
docker compose up --build
```

The database lives in the `tycoon-data` volume.

### Quality checks

```powershell
pytest --cov=app                 # 130+ unit & integration tests, ~98% coverage
ruff check . ; ruff format --check .
mypy                             # strict mode
bandit -c pyproject.toml -r app  # static security analysis
pip-audit                        # known-vulnerable dependencies
pre-commit install               # run the checks on every commit
python -m scripts.simulate_balance --hours 6   # a bot plays the game to check balancing
```

GitHub Actions (`.github/workflows/ci.yml`) runs all of the above on Python 3.12 and 3.13 and
builds + smoke-tests the Docker image.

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
* **Research** – one-time upgrades in five branches (Bureaucracy, Caffeine, Teaching,
  Technology, Marketing); each step requires the previous one.
* **Events** – every ~1-2 minutes something happens: the internet dies, students protest,
  an AI professor publishes a paper co-authored by the coffee machine… Many offer choices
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

| Pattern | Where | Why it is there |
|---|---|---|
| **Factory** | `ItemFactory` in `game/catalog.py` | Builds the right `CatalogItem` subclass from plain data; subclasses self-register with a decorator. |
| **Strategy** | `ExponentialCost` / `FlatCost`, `MilestoneProduction` / `LinearProduction` in `game/economy.py` | Each item is configured with how its price grows and how its output scales. |
| **Decorator** | `BoostedSource` in `game/production.py` | Temporary event effects wrap production sources; stacking events = wrapping twice. |
| **Observer** | `EventBus` in `game/observer.py`; `ProgressionTracker`, `AchievementTracker` subscribe | Commands publish facts; promotions, achievements and notifications react. |
| **State** | `RankState` subclasses in `game/progression.py` | Rank-specific bonuses, event frequency and promotion rules live in the state objects. |
| **Command** | `ClickCommand`, `PurchaseCommand`, `ResolveEventCommand` in `game/commands.py` | Player actions are objects the service handles uniformly. |
| **Template Method** | `Command.execute()` = `validate()` → `perform()` | Fixed algorithm, steps supplied by subclasses. |
| **Chain of Responsibility** | `game/validation.py` | Quantity → rank → prerequisite → max level → affordability; reused without the last link to explain locks in the UI. |
| **Composite** | `ResearchBranch` / `ResearchLeaf` in `game/catalog.py` | Research tree; branches and upgrades share one interface (`completed`, `total`, iteration). |
| **Adapter** | `SqlAlchemyGameRepository` | Converts between the `GameState` dataclass and six relational tables. |
| **Facade** | `GameEngine` in `game/engine.py` | Five methods hide calculator, simulator, events, observers and validation. |
| **Builder** | `GameStateBuilder` in `game/builders.py` | Creates the starting university and readable test scenarios. |
| **Iterator** | generators: `time_slices`, `GameState.iter_history`, `AchievementRegistry.newly_unlocked`, research-tree iteration | Lazy iteration over time, events, achievements and upgrades. |
| **Unit of Work** | `SqlAlchemyUnitOfWork` (context manager) | One transaction per player action. |
| **Singleton** | *deliberately not used as a class.* Settings are cached by `@lru_cache get_settings()`; everything else is injected. |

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

`scripts/simulate_balance.py` lets a greedy bot play the real engine with simulated time. With
perfect play the bot reaches Dean in ~9 min, Vice-Rector ~33 min, Rector ~1.5 h and
University Emperor ~2.7 h; human players take noticeably longer. Tune numbers in
`game/catalog_data.py`, `game/balance.py` and `game/progression.py`.

### Possible extensions

User accounts + authentication (the `X-Player-Id` header is a bearer-style id, fine for a
single-player MVP), a prestige/"new semester" reset, WebSocket push instead of polling,
PostgreSQL via `TYCOON_DATABASE_URL`, and Alembic migrations.
