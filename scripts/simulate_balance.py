"""Balance check: a simple bot plays the real engine with simulated time.

Usage::

    python -m scripts.simulate_balance --hours 6 --cps 3

The bot clicks a few times per second, always buys the cheapest affordable
thing (by "seconds of income" it costs) and picks the first free response to
events. It prints when each rank was reached - a quick way to see whether the
progression curve feels right after changing ``catalog_data.py``.
"""

from __future__ import annotations

import argparse
import contextlib

from app.domain.errors import GameError
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.engine import GameEngine
from app.game.progression import rank_state
from app.infrastructure.system import PythonRandom


def run(hours: float, cps: int, step: float = 5.0, seed: int = 1) -> None:
    engine = GameEngine(Catalog.from_specs(ALL_ITEMS), Balance(), PythonRandom(seed))
    state = engine.new_game("b" * 32, "Bot University", now=0.0)
    now = 0.0
    reached = {state.rank: 0.0}
    while now < hours * 3600:
        now += step
        if cps:
            engine.click(state, min(200, int(cps * step)), now)
        pending = state.pending_event
        if pending:
            free = next((c for c in pending.choices if c.cost.is_free), pending.choices[0])
            with contextlib.suppress(GameError):
                engine.resolve_event(state, pending.id, free.id, now)
        for _ in range(50):  # buy as much as possible this step
            snapshot = engine.snapshot(state, now)
            candidates = [i for i in snapshot.items if i.affordable]
            if not candidates:
                break
            cheapest = min(candidates, key=lambda i: i.next_cost.budget + i.next_cost.knowledge)
            engine.purchase(state, cheapest.id, 1, now)
        if state.rank not in reached:
            reached[state.rank] = now
            w = state.wallet
            report = engine.calculator.report(state, now)
            print(
                f"{now / 60:7.1f} min  {rank_state(state.rank).title:<24} "
                f"students={w.students:>9,.0f} rep={w.reputation:>11,.0f} "
                f"EUR/s={report.total.budget:>12,.1f} KP/s={report.total.knowledge:>12,.1f}"
            )
            top = sorted(report.by_source.items(), key=lambda kv: -kv[1].budget)[:3]
            rep = sorted(report.by_source.items(), key=lambda kv: -kv[1].reputation)[:3]
            print("      top EUR:", ", ".join(f"{k}={v.budget:,.0f}" for k, v in top))
            print("      top rep:", ", ".join(f"{k}={v.reputation:,.1f}" for k, v in rep))
    print(
        f"\nAfter {hours} h: rank={rank_state(state.rank).title}, "
        f"achievements={len(state.achievements)}, items={sum(state.items.values())}, "
        f"lifetime €{state.stats.lifetime_budget:,.0f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=6)
    parser.add_argument("--cps", type=int, default=3, help="clicks per second")
    args = parser.parse_args()
    run(args.hours, args.cps)
