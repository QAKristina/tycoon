"""The three HPC Lab experiments. Each returns a JSON-ready dict with its environment.

Sizes are deliberately small so they finish in about a minute on a laptop; on a
cluster, pass larger ``--seeds`` / ``--runs`` (the code path is identical).
"""

from __future__ import annotations

import os
import time
from typing import Any

from sim.executors import LocalExecutor
from sim.runner import BalanceSet, RunSpec, run_game
from sim.stats import environment, summarize

CHEAP_BOTS = ("random", "greedy-cheapest", "coffee-first", "research-rush")

# Balance variants compared by the sweep. The sweep found that a cheaper International
# Campus (the big seat building) shortens the Vice-Rector -> Rector plateau, so its cost
# went from 1.5M to 900k. "before" reproduces the old price for the comparison.
BALANCE_SETS: tuple[BalanceSet, ...] = (
    BalanceSet("before", cost_mult=(("international_campus", 1_500_000 / 900_000),)),
    BalanceSet("after"),
)


def _workers(workers: int | None) -> int:
    return workers or max(1, (os.cpu_count() or 2) - 1)


def rector_comparison(seeds: int = 50, workers: int | None = None) -> dict[str, Any]:
    """Who is the better Rector? Every strategy plays the same seeds."""
    n = _workers(workers)
    tasks = [RunSpec(s, seed) for s in (*CHEAP_BOTS, "rollout-planner") for seed in range(seeds)]
    started = time.perf_counter()
    results = list(LocalExecutor(n).map(run_game, tasks))
    return {
        "experiment": "rector_comparison",
        "question": "Who is the better Rector? Game-minutes to each rank, same seeds for all.",
        "environment": environment(n, "local-process-pool"),
        "runs": len(results),
        "seeds_per_strategy": seeds,
        "wall_seconds": round(time.perf_counter() - started, 1),
        "llm_rector": "not run: needs a local Ollama model (python -m sim run "
        "--strategies llm-rector --seeds 20)",
        "strategies": summarize(results),
    }


def balance_sweep(seeds: int = 50, workers: int | None = None) -> dict[str, Any]:
    """Same bots, same seeds, different economies: where are the dead zones?"""
    n = _workers(workers)
    bots = ("random", "greedy-cheapest", "research-rush")
    tasks = [
        RunSpec(b, seed, balance_set=bs)
        for bs in BALANCE_SETS
        for b in bots
        for seed in range(seeds)
    ]
    started = time.perf_counter()
    results = list(LocalExecutor(n).map(run_game, tasks))
    sets: dict[str, Any] = {}
    for bs in BALANCE_SETS:
        mine = [r for r in results if r.balance_set == bs.name]
        sets[bs.name] = {
            "changes": {"cost_mult": dict(bs.cost_mult)},
            "strategies": summarize(mine),
        }
    return {
        "experiment": "balance_sweep",
        "question": "How long is the Vice-Rector -> Rector plateau, and what shortens it?",
        "environment": environment(n, "local-process-pool"),
        "runs": len(results),
        "wall_seconds": round(time.perf_counter() - started, 1),
        "sets": sets,
    }


def scaling_benchmark(runs: int = 96, max_workers: int | None = None) -> dict[str, Any]:
    """Strong scaling (fixed total work) and weak scaling (fixed work per worker)."""
    top = max_workers or (os.cpu_count() or 2)
    counts = [w for w in (1, 2, 4, 8, 12, 16, 32, 64) if w <= top]
    per_worker = max(4, runs // max(counts))

    def measure(workers: int, n_runs: int) -> dict[str, float]:
        tasks = [
            RunSpec("greedy-cheapest", seed, hours=4, stop_rank="university_emperor")
            for seed in range(n_runs)
        ]
        started = time.perf_counter()
        results = list(LocalExecutor(workers).map(run_game, tasks))
        wall = time.perf_counter() - started
        game_hours = sum(r.game_seconds for r in results) / 3600
        return {
            "workers": workers,
            "runs": n_runs,
            "wall_seconds": round(wall, 2),
            "game_hours_per_second": round(game_hours / wall, 1),
        }

    strong = [measure(w, runs) for w in counts]
    weak = [measure(w, per_worker * w) for w in counts]
    base_s, base_w = strong[0]["wall_seconds"], weak[0]["wall_seconds"]
    for row in strong:
        row["speedup"] = round(base_s / row["wall_seconds"], 2)
        row["efficiency"] = round(row["speedup"] / row["workers"], 2)
    for row in weak:
        row["efficiency"] = round(base_w / row["wall_seconds"], 2)
    return {
        "experiment": "scaling",
        "question": "How much faster do we get with more workers?",
        "environment": environment(top, "local-process-pool"),
        "workload": "greedy-cheapest bot, 4 game-hours per run (~0.5 s each)",
        "note": "Wall time includes starting the worker processes (about 1 s on Windows), "
        "which limits speed-up for such short jobs; bigger batches scale better.",
        "strong_scaling": strong,
        "weak_scaling": {"runs_per_worker": per_worker, "rows": weak},
    }


# --------------------------------------------------------------------------- economy v1 vs v2

ECONOMY_BOTS = ("random", "greedy-cheapest", "coffee-first", "research-rush", "milestone-chaser")
PACING_TARGETS: dict[str, tuple[float, float]] = {  # game-minutes, from the economy brief
    "department_coordinator": (3, 5),
    "dean": (12, 20),
    "vice_rector": (30, 45),
    "rector": (60, 90),
    "university_emperor": (120, 180),
}
DEAD_ZONE_MINUTES = 3.0
DOMINANCE_LIMIT = 0.30  # no strategy may reach Rector >30% faster than the planner


def _spend_share(results: list[Any]) -> dict[str, float]:
    total: dict[str, float] = {}
    for r in results:
        for item, amount in r.spend.items():
            total[item] = total.get(item, 0.0) + amount
    grand = sum(total.values()) or 1.0
    return {k: round(100 * v / grand, 2) for k, v in sorted(total.items(), key=lambda kv: -kv[1])}


def _checks(summary: dict[str, Any], results: list[Any]) -> dict[str, Any]:
    planner = summary.get("rollout-planner")
    pacing: dict[str, Any] = {}
    for rank, (lo, hi) in PACING_TARGETS.items():
        medians = {
            name: s["ranks"][rank]["minutes"]["median"]
            for name, s in summary.items()
            if s["ranks"][rank]["minutes"]["median"] is not None
        }
        sensible = {k: v for k, v in medians.items() if k in ("rollout-planner", "greedy-cheapest")}
        pacing[rank] = {
            "target": [lo, hi],
            "medians": medians,
            "sensible_in_target": all(lo <= v <= hi for v in sensible.values()) and bool(sensible),
        }
    longest = max((r.longest_stall_minutes for r in results), default=0.0)
    dominance: dict[str, Any] = {"ok": None}
    if planner and planner["ranks"]["rector"]["minutes"]["median"]:
        base = planner["ranks"]["rector"]["minutes"]["median"]
        fastest = min(
            ((n, s["ranks"]["rector"]["minutes"]["median"]) for n, s in summary.items()
             if s["ranks"]["rector"]["minutes"]["median"]),
            key=lambda kv: kv[1],
        )  # fmt: skip
        advantage = (base - fastest[1]) / base
        dominance = {"fastest": fastest[0], "advantage_vs_planner": round(advantage, 3),
                     "ok": advantage <= DOMINANCE_LIMIT}  # fmt: skip
    spend = _spend_share(results)
    return {
        "pacing": pacing,
        "dead_zone": {"longest_minutes": longest, "ok": longest <= DEAD_ZONE_MINUTES},
        "dominance": dominance,
        "spend_share_pct": spend,
        "never_bought": [i for i, share in spend.items() if share == 0],
    }


def economy_comparison(
    seeds: int = 200, planner_seeds: int = 60, workers: int | None = None
) -> dict[str, Any]:
    """balance_v1 vs balance_v2: every bot, pacing targets, dead zones, dominance, spending."""
    n = _workers(workers)
    tasks = []
    for profile in ("balance_v1", "balance_v2"):
        bs = BalanceSet(profile, profile=profile)
        common = {"hours": 4.0, "stop_rank": "university_emperor", "balance_set": bs,
                  "stall_minutes": DEAD_ZONE_MINUTES}  # fmt: skip
        tasks += [RunSpec(b, s, **common) for b in ECONOMY_BOTS for s in range(seeds)]  # type: ignore[arg-type]
        tasks += [RunSpec("rollout-planner", s, **common) for s in range(planner_seeds)]  # type: ignore[arg-type]
    started = time.perf_counter()
    results = list(LocalExecutor(n).map(run_game, tasks))
    profiles: dict[str, Any] = {}
    for profile in ("balance_v1", "balance_v2"):
        mine = [r for r in results if r.balance_set == profile]
        summary = summarize(mine)
        for s in summary.values():
            s.pop("median_curve", None)  # keeps the JSON small
        profiles[profile] = {"strategies": summary, "checks": _checks(summary, mine)}
    return {
        "experiment": "economy_v1_v2",
        "question": "Does the level economy (v2) hit the pacing targets without dead zones?",
        "environment": environment(n, "local-process-pool"),
        "runs": len(results),
        "seeds": {"bots": seeds, "rollout-planner": planner_seeds},
        "clicks_per_second": 2.0,
        "wall_seconds": round(time.perf_counter() - started, 1),
        "targets": {k: list(v) for k, v in PACING_TARGETS.items()},
        "profiles": profiles,
    }
