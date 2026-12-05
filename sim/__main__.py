"""Command line for the batch simulator.

    python -m sim run --strategies random,greedy-cheapest --seeds 0-99 --out runs.jsonl
    python -m sim rector  --seeds 50          # "Who is the better Rector?"
    python -m sim balance --seeds 50          # balance sweep (before/after)
    python -m sim economy --seeds 200         # balance_v1 vs balance_v2, pacing checks
    python -m sim scaling --runs 96           # speed-up vs workers
    python -m sim merge part-*.jsonl --out summary.json   # after a SLURM job array

Results of the named experiments go to ``hpc/results/*.json`` with the hardware,
worker count, wall time, number of runs and git commit recorded.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path

from sim.executors import make_executor
from sim.experiments import (
    balance_sweep,
    economy_comparison,
    rector_comparison,
    scaling_benchmark,
)
from sim.runner import RunResult, RunSpec, run_game
from sim.stats import environment, summarize

RESULTS = Path(__file__).resolve().parent.parent / "hpc" / "results"


def seed_range(text: str) -> list[int]:
    if "-" in text:
        lo, hi = text.split("-", 1)
        return list(range(int(lo), int(hi) + 1))
    return list(range(int(text)))


def load_jsonl(paths: list[str]) -> Iterator[RunResult]:
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                yield RunResult(**json.loads(line))


def save(name: str, data: dict[str, object]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m sim",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run strategies x seeds, write JSON lines")
    run.add_argument("--strategies", default="greedy-cheapest")
    run.add_argument("--seeds", default="10", help="'N' (0..N-1) or 'A-B'")
    run.add_argument("--hours", type=float, default=4.0)
    run.add_argument("--executor", default="local", choices=["serial", "local", "slurm", "mpi"])
    run.add_argument("--workers", type=int, default=None)
    run.add_argument("--out", default="runs.jsonl")

    merge = sub.add_parser("merge", help="merge JSON-lines files into a summary")
    merge.add_argument("files", nargs="+")
    merge.add_argument("--out", default="summary.json")

    for name in ("rector", "balance"):
        p = sub.add_parser(name)
        p.add_argument("--seeds", type=int, default=50)
        p.add_argument("--workers", type=int, default=None)
    economy = sub.add_parser("economy", help="balance_v1 vs balance_v2 with pacing checks")
    economy.add_argument("--seeds", type=int, default=200)
    economy.add_argument("--planner-seeds", type=int, default=60)
    economy.add_argument("--workers", type=int, default=None)
    scaling = sub.add_parser("scaling")
    scaling.add_argument("--runs", type=int, default=96)
    scaling.add_argument("--max-workers", type=int, default=None)

    args = parser.parse_args(argv)

    if args.command == "run":
        executor = make_executor(args.executor, args.workers)
        tasks = [
            RunSpec(s, seed, hours=args.hours)
            for s in args.strategies.split(",")
            for seed in seed_range(args.seeds)
        ]
        started = time.perf_counter()
        with Path(args.out).open("w", encoding="utf-8") as out:
            for i, result in enumerate(executor.map(run_game, tasks), 1):
                out.write(json.dumps(result.to_json()) + "\n")
                print(f"\r{i} runs done", end="", file=sys.stderr)
        print(f"\nwrote {args.out} in {time.perf_counter() - started:.1f} s", file=sys.stderr)
        return 0

    if args.command == "merge":
        results = list(load_jsonl(args.files))
        summary = {
            "environment": environment(0, "merge"),
            "runs": len(results),
            "strategies": summarize(results),
        }
        Path(args.out).write_text(json.dumps(summary, indent=1), encoding="utf-8")
        print(f"merged {len(results)} runs into {args.out}")
        return 0

    if args.command == "rector":
        path = save("rector_comparison", rector_comparison(args.seeds, args.workers))
    elif args.command == "economy":
        path = save(
            "economy_v1_v2", economy_comparison(args.seeds, args.planner_seeds, args.workers)
        )
    elif args.command == "balance":
        path = save("balance_sweep", balance_sweep(args.seeds, args.workers))
    else:
        path = save("scaling", scaling_benchmark(args.runs, args.max_workers))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
