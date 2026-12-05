"""Batch simulator: determinism, executors, statistics."""

from __future__ import annotations

import pytest

from sim.executors import SerialExecutor, SlurmArrayExecutor
from sim.runner import BalanceSet, RunSpec, run_game
from sim.stats import describe, quantile, summarize


def test_same_spec_same_result() -> None:
    a = run_game(RunSpec("random", 3, hours=0.5))
    b = run_game(RunSpec("random", 3, hours=0.5))
    assert a.rank_seconds == b.rank_seconds and a.final == b.final


@pytest.mark.parametrize("strategy", ["random", "greedy-cheapest", "coffee-first", "research-rush"])
def test_bots_make_progress(strategy: str) -> None:
    result = run_game(RunSpec(strategy, 1, hours=0.5))
    assert result.purchases > 0
    assert result.rank_seconds["department_coordinator"] is not None
    assert result.curve and result.curve[0][0] <= 1.0


def test_planner_bot_runs() -> None:
    result = run_game(RunSpec("rollout-planner", 1, hours=0.25))
    assert result.purchases > 0 and result.decision_ms_mean > 0


def test_balance_set_changes_prices() -> None:
    _, catalog = BalanceSet("x", cost_mult=(("library", 2.0),)).build()
    assert catalog.get("library").base_cost.budget == 1_800


def test_slurm_slices_cover_all_tasks_once() -> None:
    tasks = list(range(10))
    slices = [SlurmArrayExecutor(i, 3, SerialExecutor()).my_slice(tasks) for i in range(3)]
    assert sorted(t for s in slices for t in s) == tasks
    out = list(SlurmArrayExecutor(1, 3, SerialExecutor()).map(lambda t: t * 2, tasks))
    assert out == [2, 8, 14]


def test_statistics() -> None:
    assert quantile([1, 2, 3, 4], 0.5) == 2.5
    assert describe([])["n"] == 0
    results = [run_game(RunSpec("greedy-cheapest", s, hours=0.25)) for s in range(3)]
    summary = summarize(results)
    assert summary["greedy-cheapest"]["runs"] == 3
    assert summary["greedy-cheapest"]["ranks"]["department_coordinator"]["reached_pct"] == 100
