# Demo script: 3rd HPC & AI Forum (5–7 minutes)

**Setup, 10 minutes before the talk:**
1. Start the game with `uvicorn app.main:app --port 8000`. Check the log line
   `System check: AI provider=… Ollama=… HPC results=rector_comparison, balance_sweep, scaling`.
2. Open `http://localhost:8000/?demo=1` in full screen (F11) on the 1920×1080 projector.
3. If you use a local model: run `ollama run llama3.2:3b` once so it is loaded, and start the
   server with `TYCOON_AI_PROVIDER=ollama`. The demo bar should show `🧠 llama3.2:3b`.

| Time | Scene | What you do | What you say |
|---|---|---|---|
| 0:00 | **Hook** | Click the main hall a few times. Open *Campus* and build a classroom. | "One student, one classroom, one dream. This is University Tycoon, a playful model of a *fictional* university." |
| 0:30 | **The world** | Pan the busy demo campus. Click *⚡ Trigger event* and pick an answer. Point at the rank card. | "Money, knowledge, reputation, students, staff, random crises… a university is a complex system. Everything you see is computed by one engine on the server." |
| 1:15 | **AI Rector** | Click *🤖 Start AI Rector*, then *100×*. The diary fills up and the purple rings show what the AI built. | "Now an AI runs the university. It reads the state as JSON, simulates possible futures, and decides. It writes a diary, too." |
| 2:15 | **Guardrails** | Point at the brain badge and the diary meta line. | "The AI decides, but the engine owns the numbers. Every choice must be a legal action and goes through the same checks as my click. If the model is slow or says something silly, we fall back to the planner. This runs on a small local model on this laptop, with no internet." |
| 3:15 | **HPC Lab** | Click *🖥️ HPC Lab*. Show the box plot and switch Dean / Rector. | "We played hundreds of university futures in parallel. Who is the better Rector? The AI planner is fastest to Dean… but in the late game a *random* player wins. You only learn that from many simulations." |
| 4:15 | **Live run** | Click *▶ Run a mini-simulation* and let it fill. Scroll to *Balancing* and *Scaling*. | "200 more futures, right now, on 8 cores. The sweep found a slow phase in the economy, and we fixed it. More cores, more futures per second. A cluster adds nodes the same way. The SLURM scripts are in the repo." |
| 5:15 | **Real-world bridge** | Go back to the campus at 1×. | "Digital twin, AI decisions with guardrails, parallel simulation: the same recipe works for real planning. Timetables, budgets, energy, public services." |
| 5:45 | *(optional)* **Engineering** | Show `docs/architecture.md`. | "One pure engine, about 200 tests, strict typing, design patterns where they are real." |

## The 2-minute version

1. **(20 s)** Open the demo campus: "a playful digital twin of a fictional university".
2. **(50 s)** Click *Start AI Rector*, then *100×*: "the AI decides, the engine owns the numbers".
3. **(40 s)** Open the HPC Lab: show the box plot and click *Run a mini-simulation*.
4. **(10 s)** Real-world bridge sentence.

## Backups

| Problem | What to do |
|---|---|
| No network, or Ollama does not start | Nothing: the planner brain works offline. The badge says "planner" or "offline brain". |
| Laptop is slow | Skip the live mini-simulation. The committed charts are already in the HPC Lab. |
| Something looks broken | Click *↺ Reset demo* (a fresh demo campus in about 1 s). |
| Server crashed | Restart uvicorn. The demo opens again with `?demo=1`. |

All numbers on screen are fictional game values or our own measurements on this laptop. Nothing
refers to real students, real finances or real institutions.
