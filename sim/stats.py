"""Small, dependency-free statistics over run results (no pandas needed)."""

from __future__ import annotations

import math
import os
import platform
import subprocess  # nosec B404 - only runs `git rev-parse` with fixed arguments
import sys
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sim.runner import RANK_KEYS, RunResult

ROOT = Path(__file__).resolve().parent.parent


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile of sorted-or-not ``values`` (q in 0..1)."""
    if not values:
        return math.nan
    data = sorted(values)
    pos = (len(data) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return data[lo] + (data[hi] - data[lo]) * (pos - lo)


def describe(values: list[float]) -> dict[str, float | int | None]:
    """Distribution summary used by the charts (box plot numbers + mean)."""
    if not values:
        return {"n": 0, "min": None, "p10": None, "q1": None, "median": None,
                "q3": None, "p90": None, "max": None, "mean": None}  # fmt: skip
    return {
        "n": len(values),
        "min": round(min(values), 2),
        "p10": round(quantile(values, 0.10), 2),
        "q1": round(quantile(values, 0.25), 2),
        "median": round(quantile(values, 0.50), 2),
        "q3": round(quantile(values, 0.75), 2),
        "p90": round(quantile(values, 0.90), 2),
        "max": round(max(values), 2),
        "mean": round(sum(values) / len(values), 2),
    }


def summarize(results: Iterable[RunResult], group_by: str = "strategy") -> dict[str, Any]:
    """Per group: how many runs reached each rank and how long it took (in game-minutes)."""
    groups: dict[str, list[RunResult]] = defaultdict(list)
    for result in results:
        groups[str(getattr(result, group_by))].append(result)

    summary: dict[str, Any] = {}
    for key, runs in sorted(groups.items()):
        ranks: dict[str, Any] = {}
        for rank in RANK_KEYS[1:]:
            seconds = [r.rank_seconds[rank] for r in runs]
            times = [t / 60 for t in seconds if t is not None]
            ranks[rank] = {"reached_pct": round(100 * len(times) / len(runs), 1),
                           "minutes": describe(times)}  # fmt: skip
        summary[key] = {
            "runs": len(runs),
            "ranks": ranks,
            "stalled_runs_pct": round(100 * sum(r.stalls > 0 for r in runs) / len(runs), 1),
            "stalled_minutes": describe([r.stalled_minutes for r in runs]),
            "decision_ms": describe([r.decision_ms_mean for r in runs]),
            "wall_seconds": describe([r.wall_seconds for r in runs]),
            "fallbacks": sum(r.fallbacks for r in runs),
            "median_curve": median_curve([r.curve for r in runs]),
        }
    return summary


def median_curve(curves: list[list[list[float]]]) -> list[list[float]]:
    """Point-wise median of the resource curves: [minute, €/s, KP/s, reputation, students]."""
    by_minute: dict[float, list[list[float]]] = defaultdict(list)
    for curve in curves:
        for point in curve:
            by_minute[point[0]].append(point)
    out = []
    for minute in sorted(by_minute):
        points = by_minute[minute]
        if len(points) < max(1, len(curves) // 2):
            break  # fewer than half the runs are still playing: the median is meaningless
        medians = [round(quantile([p[i] for p in points], 0.5), 2) for i in (1, 2, 3, 4)]
        out.append([minute, *medians])
    return out


def git_commit() -> str:
    try:
        out = subprocess.run(  # nosec B603 B607 - fixed command, no user input
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=5, check=True,
        )  # fmt: skip
        dirty = subprocess.run(  # nosec B603 B607
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=ROOT, capture_output=True, text=True, timeout=5, check=True,
        )  # fmt: skip
        return out.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def environment(workers: int, executor: str) -> dict[str, Any]:
    """Where and how the numbers were measured. Laptop results stay labelled as such."""
    slurm = os.environ.get("SLURM_JOB_ID")
    return {
        "measured_on": "slurm-cluster" if slurm else "local-machine",
        "slurm_job_id": slurm,
        "nodes": int(os.environ.get("SLURM_JOB_NUM_NODES", "1")),
        "executor": executor,
        "workers": workers,
        "cpu_count": os.cpu_count(),
        "processor": platform.processor() or platform.machine(),
        "platform": platform.platform(terse=True),
        "python": sys.version.split()[0],
        "git_commit": git_commit(),
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
