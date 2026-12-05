"""HPC Lab service: serves ``hpc/results/*.json`` and runs one small batch at a time.

The mini-simulation plays a few hundred quick games with the cheap bots on a
local process pool in a background thread; the browser polls its progress.
Only one job runs at a time so a demo laptop cannot be overloaded.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sim.executors import LocalExecutor
from sim.runner import RunResult, RunSpec, run_game
from sim.stats import environment, summarize

log = logging.getLogger("tycoon.hpc")

RESULTS_DIR = Path(__file__).resolve().parent.parent.parent / "hpc" / "results"
RESULT_FILES = ("rector_comparison", "balance_sweep", "scaling", "llm_rector", "economy_v1_v2")
MINI_BOTS = ("random", "greedy-cheapest", "coffee-first", "research-rush")


@dataclass(slots=True)
class MiniSim:
    total: int
    workers: int
    started: float = field(default_factory=time.time)
    done: int = 0
    finished: bool = False
    error: str | None = None
    wall_seconds: float = 0.0
    results: list[RunResult] = field(default_factory=list)

    def view(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "done": self.done,
            "workers": self.workers,
            "finished": self.finished,
            "error": self.error,
            "wall_seconds": round(self.wall_seconds or time.time() - self.started, 1),
            "game_hours": round(sum(r.game_seconds for r in self.results) / 3600, 1),
            "strategies": summarize(self.results) if self.results else {},
        }


class HpcLab:
    def __init__(self, results_dir: Path = RESULTS_DIR, max_workers: int = 4) -> None:
        self._dir = results_dir
        self._workers = max(1, min(max_workers, (os.cpu_count() or 2) - 1))
        self._job: MiniSim | None = None
        self._lock = threading.Lock()

    def results(self) -> dict[str, Any]:
        """The committed experiment files (only the known names are ever read)."""
        out: dict[str, Any] = {}
        for name in RESULT_FILES:
            path = self._dir / f"{name}.json"
            if path.is_file():
                out[name] = json.loads(path.read_text(encoding="utf-8"))
        return out

    def loaded(self) -> list[str]:
        return [n for n in RESULT_FILES if (self._dir / f"{n}.json").is_file()]

    def start(self, seeds: int = 50) -> dict[str, Any]:
        with self._lock:
            if self._job is not None and not self._job.finished:
                return self._job.view()  # already running: just report progress
            tasks = [RunSpec(b, 10_000 + s, hours=3) for b in MINI_BOTS for s in range(seeds)]
            self._job = MiniSim(total=len(tasks), workers=self._workers)
            job = self._job
        threading.Thread(target=self._run, args=(job, tasks), daemon=True).start()
        return job.view()

    def status(self) -> dict[str, Any] | None:
        job = self._job
        if job is None:
            return None
        view = job.view()
        if job.finished:
            view["environment"] = environment(job.workers, "local-process-pool")
        return view

    def _run(self, job: MiniSim, tasks: list[RunSpec]) -> None:
        started = time.perf_counter()
        try:
            for result in LocalExecutor(job.workers).map(run_game, tasks):
                job.results.append(result)
                job.done += 1
        except Exception as exc:  # pragma: no cover - reported to the UI instead
            log.exception("mini-simulation failed")
            job.error = str(exc)
        job.wall_seconds = time.perf_counter() - started
        job.finished = True
