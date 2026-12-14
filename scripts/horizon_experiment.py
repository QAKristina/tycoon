"""Run from the Tycoon project root (Python 3.12+)."""

import csv
import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from sim.runner import BalanceSet, RunSpec, run_game
from sim.stats import describe, environment
from sim.strategies import SIM_PLANNER

# Experiment settings: edit these values before running.
SEEDS = 100
WORKERS = 6
HORIZONS = [5, 10, 20, 30, 60]  # Game minutes
PROFILE = "balance_v1"
HOURS = 4
OUTPUT = Path("horizon_results")
RANKS = ["dean", "vice_rector", "rector"]


def simulate(task):
    group, strategy, seed, horizon = task
    overrides = () if horizon is None else (("horizon", horizon * 60),)
    spec = RunSpec(
        strategy,
        seed,
        hours=HOURS,
        balance_set=BalanceSet(name=PROFILE, profile=PROFILE),
        planner=overrides,
    )
    return {"group": group, "spec": asdict(spec), **run_game(spec).to_json()}


def capped_time(row, rank):
    # Unreached goals count as the full experiment duration.
    seconds = row["rank_seconds"][rank]
    if seconds is None:
        return HOURS * 60
    return min(seconds / 60, HOURS * 60)


def compare_with_baseline(rows, baseline):
    # Compare the same seeds against the 10-minute planner.
    differences = [
        capped_time(row, "rector") - capped_time(baseline[row["seed"]], "rector") for row in rows
    ]
    rng = random.Random(2026)
    samples = []
    for _ in range(5000):
        sample = rng.choices(differences, k=len(differences))
        samples.append(sum(sample) / len(sample))
    samples.sort()
    return {
        "delta_vs_10_mean_min": sum(differences) / len(differences),
        "ci95_low": samples[125],
        "ci95_high": samples[4874],
    }


def summarize(rows, groups):
    baseline = {row["seed"]: row for row in rows if row["group"] == "Planner 10"}
    summary = []
    for group, _, _ in groups:
        games = sorted(
            (row for row in rows if row["group"] == group),
            key=lambda row: row["seed"],
        )
        record = {"group": group, "n": len(games)}
        for rank in RANKS:
            times = [
                row["rank_seconds"][rank] / 60
                for row in games
                if row["rank_seconds"][rank] is not None
            ]
            record[rank + "_success_pct"] = 100 * len(times) / len(games)
            record[rank + "_median_success_min"] = describe(times)["median"]
            record[rank + "_mean_capped_min"] = sum(capped_time(row, rank) for row in games) / len(
                games
            )
        record.update(compare_with_baseline(games, baseline))
        record["median_wall_seconds"] = describe([row["wall_seconds"] for row in games])["median"]
        summary.append(record)
    return summary


def main():
    if (
        min(SEEDS, WORKERS, HOURS, *HORIZONS) <= 0
        or 10 not in HORIZONS
        or len(set(HORIZONS)) != len(HORIZONS)
    ):
        raise ValueError("Use positive settings and unique horizons including 10.")
    groups = [("Random", "random", None), ("Greedy", "greedy-cheapest", None)]
    for horizon in HORIZONS:
        groups.append((f"Planner {horizon}", "rollout-planner", horizon))

    tasks = []
    for group, strategy, horizon in groups:
        for seed in range(SEEDS):
            tasks.append((group, strategy, seed, horizon))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    rows = []
    # Exclusive creation prevents accidentally overwriting an earlier experiment.
    with (
        (OUTPUT / "runs.jsonl").open("x", encoding="utf-8") as file,
        ProcessPoolExecutor(max_workers=WORKERS) as pool,
    ):
        for index, row in enumerate(pool.map(simulate, tasks), 1):
            rows.append(row)
            file.write(json.dumps(row) + "\n")
            file.flush()
            print(f"{index}/{len(tasks)} {row['group']} seed={row['seed']}", flush=True)

    summary = summarize(rows, groups)
    with (OUTPUT / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)

    report = {
        "environment": environment(WORKERS, "local"),
        "arguments": {
            "seeds": SEEDS,
            "workers": WORKERS,
            "horizons": HORIZONS,
            "profile": PROFILE,
            "hours": HOURS,
            "out": str(OUTPUT),
        },
        "planner_defaults": asdict(SIM_PLANNER),
        "elapsed_seconds": time.perf_counter() - started,
        "runs": len(rows),
        "summary": summary,
    }
    (OUTPUT / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Results saved in {OUTPUT}")


if __name__ == "__main__":
    main()
