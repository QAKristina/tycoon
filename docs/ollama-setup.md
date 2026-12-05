# Setting up Ollama for the AI Rector (Windows)

The AI Rector works without this: the default "planner" brain is offline and free. Ollama
lets a small local language model write the decisions instead. There is no internet use and
no API key.

## 1. Install Ollama (about 1 GB)

```powershell
winget install --id Ollama.Ollama --exact --source winget
```

Or download the installer from <https://ollama.com/download>. Ollama then runs in the
background (look for the llama icon in the system tray) and listens on `http://127.0.0.1:11434`.

Check it in a **new** terminal:

```powershell
ollama --version
```

## 2. Download a model (about 2 GB, once)

```powershell
ollama pull llama3.2:3b
```

A 3B model fits in a 6 GB GPU (for example an RTX 2060) and answers in a few seconds. Without
a GPU it also works on the CPU, only more slowly. If the AI often falls back to the planner
because of timeouts, raise `TYCOON_AI_TIMEOUT` (for example to `20`).

Optional quick test:

```powershell
ollama run llama3.2:3b "Say hello in five words."
```

## 3. Start the game with the Ollama brain

```powershell
$env:TYCOON_AI_PROVIDER = "ollama"
# optional: $env:TYCOON_OLLAMA_MODEL = "llama3.2:3b"; $env:TYCOON_AI_TIMEOUT = "15"
uvicorn app.main:app --port 8000
```

The startup log should say
`System check: AI provider=ollama, ... Ollama=Ollama is up, model 'llama3.2:3b' is available`.
In the game (`?demo=1`), the demo bar shows `🧠 llama3.2:3b`, and diary entries show
`ollama · llama3.2:3b`.

To make it permanent, put the same settings in a `.env` file next to `pyproject.toml`. That
file is ignored by git:

```text
TYCOON_AI_PROVIDER=ollama
TYCOON_OLLAMA_MODEL=llama3.2:3b
TYCOON_AI_TIMEOUT=15
```

## 4. (Optional) Measure the LLM Rector

```powershell
python -m sim run --strategies llm-rector --seeds 0-9 --hours 2 --workers 1 --out llm.jsonl
python -m sim merge llm.jsonl --out hpc/results/llm_rector.json
```

Use one worker, because the GPU serves one model. Each decision takes seconds, so keep the
sample small.

## Before the talk

* Run `ollama run llama3.2:3b "hi"` once, so the model is already loaded in memory.
* If anything goes wrong on stage, nothing breaks: the game falls back to the planner and shows
  the "offline brain" badge.
