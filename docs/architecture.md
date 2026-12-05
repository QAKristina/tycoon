# Architecture

```text
frontend/ (vanilla JS, canvas)  ──/api──►  app/api           thin FastAPI routes + Pydantic schemas
                                              │
              ┌───────────────────────────────┼───────────────────────────────┐
              ▼                               ▼                               ▼
   app/game/services.py            app/ai/service.py + runner.py      app/hpc/lab.py
   load → engine → save,           AI Rector: modes, diary, cadence,   committed results +
   locks, idempotency, demo clock  background thread                    live mini-simulation
              │                               │                               │
              └──────────────┬────────────────┘                               ▼
                             ▼                                         sim/ (batch simulator)
                 app/game/engine.py  GameEngine facade ◄──────────────  strategies, runner,
                 pure, seeded, no I/O                                   executors, stats
                             │
     app/game/* catalog · economy · production · simulation · events · progression ·
                achievements · commands · validation · actions
                             │
                 app/domain  dataclasses, enums, errors, Protocols
                             ▲
                 app/infrastructure  SQLAlchemy tables, repositories, unit of work, clock
```

**Rules live only in `app/game/`.** Route handlers translate HTTP; services orchestrate; the
frontend displays server snapshots. The AI and the bots act only through
`GameEngine.legal_actions()` / `GameEngine.apply()`, which run the same commands and the same
validation chain as a human click.

**Determinism:** all randomness goes through an injected `RandomSource`
(`app/game/rng.py`), and event ids are derived from the player id and an event counter. So the
same seed plus the same commands gives the same game. This is tested in
`tests/unit/test_agent_api.py`.

**Persistence:** game state is stored in `players`, `player_items`, `player_achievements`,
`active_modifiers`, `event_log` and `processed_requests`. AI mode, the demo clock and the AI
decision log are stored in `player_settings` and `ai_decisions`. These are new tables, so
`create_all` adds them to existing databases without a migration.

## Design patterns (only the real ones)

| Pattern | File · class | Why it is there |
|---|---|---|
| Facade | `app/game/engine.py` · `GameEngine` | A few methods (`sync`, `apply`, `legal_actions`, `advance`, `snapshot`…) hide the calculator, simulator, events, observers and validation. |
| Command + Template Method | `app/game/commands.py` · `Command.execute()` → `validate()` → `perform()` | Every action (human, AI or bot) is an object handled uniformly. |
| Chain of Responsibility | `app/game/validation.py` · `PurchaseValidator` chain | quantity → rank → prerequisite → max level → affordability. |
| Strategy | `app/game/economy.py` · `ExponentialCost`, `MilestoneProduction`… | How prices grow and output scales, per item. |
| Strategy | `app/ai/providers.py` · `PlannerRector`, `OllamaRector` (`RectorProvider`) | The decision maker is chosen in configuration. |
| Strategy | `sim/strategies.py` · `RandomStrategy`, `GreedyCheapest`, `PlannerStrategy`… | Bots compared by the HPC experiments. |
| Strategy | `sim/executors.py` · `LocalExecutor`, `SlurmArrayExecutor`, `MPIExecutor` | Same simulation code, different hardware. |
| Proxy | `app/ai/providers.py` · `GuardedRector` | Wraps a language model with a timeout, validation, a retry, content rules, a circuit breaker and a planner fallback. It returns the decision plus metadata. |
| Decorator | `app/game/production.py` · `BoostedSource` | Temporary event effects wrap production sources. |
| Observer | `app/game/observer.py` · `EventBus`; `ProgressionTracker`, `AchievementTracker` | Commands publish facts; promotions and achievements react. |
| State | `app/game/progression.py` · `RankState` subclasses | Rank-specific bonuses, event frequency and promotion rules. |
| Factory | `app/game/catalog.py` · `ItemFactory` | Builds typed catalogue items from plain data. |
| Composite | `app/game/catalog.py` · `ResearchBranch` / `ResearchLeaf` | The research tree. |
| Builder | `app/game/builders.py` · `GameStateBuilder` (`starting_university`, `demo_university`) | New games, the demo campus and readable test scenarios. |
| Adapter / Repository | `app/infrastructure/repositories/*` · `SqlAlchemyGameRepository`, `SqlAlchemySessionRepository` | Dataclasses ↔ relational tables. |
| Unit of Work | `app/infrastructure/unit_of_work.py` · `SqlAlchemyUnitOfWork` | One transaction per action (a context manager). |
| Iterator / Generator | `time_slices`, `iter_history`, every `Executor.map` | Lazy time slicing; simulation results stream back as they finish. |

Deliberately **not** used: the Singleton pattern. Settings are cached by `@lru_cache get_settings()`;
everything else is injected (`app/core/dependencies.py` is the composition root).

## Python features shown

* Dataclasses (`frozen`, `slots`), `Protocol` and `ABC`, and generators.
* Decorators (`@ItemFactory.register`, `@ACHIEVEMENTS.register`, `@contextmanager`).
* Context managers (unit of work, per-player lock).
* Dependency injection (constructors + FastAPI `Depends`).
* Threads (AI runner) and processes (batch simulator).
* Strict mypy over `app/` and `sim/`.
