# AI and HPC in University Tycoon: a plain-language guide

## The idea in one picture

```text
                        ┌──────────────────────────────┐
                        │  ONE game engine (app/game)  │
                        │  the rules of the university │
                        │  pure Python, seeded, exact  │
                        └──────┬──────────┬──────────┬─┘
                               │          │          │
          ┌────────────────────┘          │          └────────────────────┐
          ▼                               ▼                               ▼
 ┌─────────────────┐            ┌──────────────────┐            ┌──────────────────────┐
 │  Web game       │            │  AI Rector       │            │  HPC batch simulator │
 │  a human plays  │            │  an AI plays     │            │  bots play thousands │
 │  (browser)      │            │  (app/ai)        │            │  of games (sim/)     │
 └─────────────────┘            └──────────────────┘            └──────────────────────┘
```

A university is a complex system: money, knowledge, reputation, students, staff and random
crises all influence each other. The game is a playful **digital twin** of a *fictional*
university. Because the rules live in one engine, three very different things can use them:

1. **A human** plays in the browser.
2. **An AI Rector** reads the game state and makes management decisions by itself.
3. **A batch simulator** plays thousands of futures in parallel. It is used to compare
   decision-makers and to balance the economy.

The same approach works for real planning problems, such as timetables, budgets, energy use in
buildings or public services. You build a model of the system, let an AI propose decisions, and
test those decisions on many simulated futures before trying them in reality.

## The AI Rector: "the AI decides, the engine owns the numbers"

1. **Observe.** The server turns the game state into about 400 tokens of JSON: rank, resources,
   income, active crises and the list of **legal actions**.
2. **Plan.** A *rollout planner* tries every promising action in a copy of the game. For each one
   it plays about 10 minutes of possible futures, with random events included, and measures how
   much better or worse things get. These numbers are attached to each action as `projected`.
   The language model never has to calculate anything.
3. **Decide.** One of the following "brains" picks an action:
   * The **planner** itself picks the best-scoring action and writes a funny diary line from
     templates. It is free, works offline and is deterministic. This is the default.
   * A **small open-weights language model** running locally through Ollama (for example a 3B
     model on the demo laptop) reads the JSON and answers with
     `{"action_id", "reasoning", "expected_effect"}`.
4. **Guard.** Every answer is checked:
   * The JSON must match a Pydantic schema.
   * `action_id` must be one of the legal actions.
   * The text passes a blocklist: no nationalities, politics or insults.
   * The text has a length limit.

   A bad answer gets one retry and then falls back to the planner. A slow or unreachable model
   (10-second timeout) switches the "offline brain" badge on and uses the planner for a minute.
   The demo never stalls.
5. **Act.** The chosen action goes through **the same validation as a human click** (rank,
   prerequisites, price, idempotency key). The AI can never set money or skip a rule.
6. **Log.** Every decision is stored and shown in the **Rector's Diary**, together with the
   observation hash, the chosen action, the reasoning, the model, the prompt version and the
   latency.

The AI runs in the background on the server. It decides every 25 game-seconds, or immediately
after a crisis, a promotion, or when the budget passes the price of the next purchase. The game
never waits for it.

**Advisor mode:** the AI only *suggests* and a human clicks *Accept*. **Autopilot:** the AI acts
by itself.

## The HPC part: why a game needs parallel computing

The game itself does not need a supercomputer. *Designing and evaluating decision-makers* for
a complex system does. One game is cheap (≈0.2–3 s of CPU), but answering real questions needs
many games:

* **Who is the better Rector?** Every strategy has to play the *same* hundreds of random
  futures. One lucky game proves nothing; a distribution does.
* **Is the economy fair?** Several bots × many seeds × several balance variants run to look for
  dead zones and dominant strategies.
* **How good is the AI?** Language-model decisions take seconds each. Evaluating an LLM Rector
  over 50 games is the expensive part, and a GPU cluster helps most there.

Each game is independent, so the work is "embarrassingly parallel". The same code runs:

| Where | How | Command |
|---|---|---|
| this laptop | process pool, one process per core | `python -m sim rector` |
| a cluster | SLURM job array, each task a slice of the seeds | `sbatch hpc/slurm/sweep.sbatch` |
| many nodes | MPI scatter/gather (`pip install .[hpc]`) | `srun python -m sim run --executor mpi` |

### What we measured

All numbers below come from the **development laptop** (AMD Ryzen, 12 logical CPUs), not a
cluster. The SLURM scripts are *cluster-ready but have not been run on a cluster yet*. The files
in `hpc/results/` record the hardware, worker count, wall time and git commit.

**Who is the better Rector?** 5 strategies × 30 seeds, 150 games in 67 s on 11 workers. The
table shows median game-minutes (lower is better):

| Strategy | Dean | Vice-Rector | Rector |
|---|---|---|---|
| 🤖 AI planner (rollouts) | **12** | 47.5 | 101.5 |
| 🛒 Greedy (cheapest first) | 14 | **44** | 99 |
| 🔬 Research rush | 16 | 48 | 99 |
| 🎲 Random | 22 | 49 | **83.5** |
| ☕ Coffee first | 21 | 54 | 108.5 |

What this shows:

* The planner is the fastest to Dean.
* It is competitive in the mid game.
* In the late game a *random* player is surprisingly the best. Random players save money
  by accident and then buy big buildings.

This is exactly the kind of finding you only get from many simulated games. It is also an
honest limitation: the planner only looks 10 minutes ahead. The simulator found three planner
bugs while it was being built: it was too short-sighted, its "wait" meant two different things,
and it valued knowledge like money.

**Balancing.** In the sweep, the longest plateau was Vice-Rector → Rector. Making the
International Campus (the big seat building) cheaper, €1.5M → €900k, shortened the median time
to Rector for the random bot (90.5 → 83.5 min) and the greedy bot (106 → 99 min). The earlier
ranks did not change.

**Scaling** was measured with 48 games and a fixed workload (strong scaling):

| Workers | 1 | 2 | 4 | 8 | 12 |
|---|---|---|---|---|---|
| Speed-up | 1.0× | 1.8× | 3.1× | **3.75×** | 3.6× |

Speed-up stops at about 4× because the laptop has 6 physical cores (12 threads), starting worker
processes costs about 1 s on Windows, and each game is short. A cluster run with more and longer
games is the next step. That result is not available yet and is not claimed here.

**LLM Rector** (`hpc/results/llm_rector.json`) used `llama3.2:3b` through Ollama on the
laptop's RTX 2060, over 3 seeds of 1 game-hour each:

* The median time per decision was **1.1 s**, against 0.02 s for the planner alone.
* **4 of 180** decisions (2%) fell back to the planner.
* All 3 games reached Dean, in a median of 23 min (the planner: 14 min).

The model only decides once per game-minute, so this is a feasibility and latency test, not a
fair race. A bigger sample, and bigger models, are what a GPU cluster would be for.

### Not done (yet)

* **A real cluster run.** See `hpc/slurm/`.
* **A larger LLM sample** (`python -m sim run --strategies llm-rector --seeds 0-19 --executor serial`).
