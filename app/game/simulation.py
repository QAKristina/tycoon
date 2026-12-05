"""Server-side time simulation.

The browser never tells the server how much was produced. Instead the server
stores ``last_tick_at`` and, on every request, integrates production over the
elapsed time (capped by the offline limit). The interval is split into slices
so that students growing or an event modifier expiring mid-interval is handled
correctly.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from app.domain.models import GameState
from app.game.balance import Balance
from app.game.production import ProductionCalculator


def time_slices(
    start: float, end: float, max_step: float, breakpoints: Iterable[float] = ()
) -> Iterator[tuple[float, float]]:
    """Yield consecutive ``(t0, t1)`` intervals covering ``[start, end]``.

    No slice is longer than ``max_step`` and every breakpoint inside the range
    (e.g. a modifier expiry time) is a slice boundary.
    """
    if max_step <= 0:
        raise ValueError("max_step must be positive")
    boundaries = sorted({b for b in breakpoints if start < b < end})
    t = start
    for boundary in [*boundaries, end]:
        while t < boundary:
            nxt = min(boundary, t + max_step)
            yield t, nxt
            t = nxt


@dataclass(frozen=True, slots=True)
class SimulationResult:
    seconds: float = 0.0
    budget: float = 0.0
    knowledge: float = 0.0
    reputation: float = 0.0
    students: float = 0.0
    capped: bool = False


class Simulator:
    def __init__(self, calculator: ProductionCalculator, balance: Balance) -> None:
        self._calculator = calculator
        self._balance = balance

    def advance(self, state: GameState, now: float) -> SimulationResult:
        start = state.last_tick_at
        if now <= start:
            return SimulationResult()

        elapsed = min(now - start, self._balance.offline_cap_seconds)
        step = max(self._balance.tick_seconds, elapsed / self._balance.max_slices)
        breakpoints = [m.expires_at for m in state.modifiers]
        wallet = state.wallet
        before = (wallet.budget, wallet.knowledge, wallet.reputation, wallet.students)
        # Items, rank and achievements cannot change while time passes, so the permanent
        # bonus table is built once per call (a big speed-up for headless simulations).
        table = self._calculator.bonus_table(state)

        for t0, t1 in time_slices(start, start + elapsed, step, breakpoints):
            report = self._calculator.report(state, t0, table)
            dt = t1 - t0
            rates = report.total
            wallet.budget = max(0.0, wallet.budget + rates.budget * dt)  # upkeep can be > income
            wallet.knowledge += max(0.0, rates.knowledge) * dt
            wallet.reputation += max(0.0, rates.reputation) * dt
            if wallet.students < report.capacity:
                wallet.students = min(report.capacity, wallet.students + rates.attraction * dt)

        gained_budget = wallet.budget - before[0]
        gained_knowledge = wallet.knowledge - before[1]
        state.stats.lifetime_budget += gained_budget
        state.stats.lifetime_knowledge += gained_knowledge
        state.stats.peak_students = max(state.stats.peak_students, wallet.students)

        # Anti auto-clicker token bucket refills with real time.
        state.click_tokens = min(
            self._balance.click_burst,
            state.click_tokens + (now - start) * self._balance.max_clicks_per_second,
        )
        state.last_tick_at = now
        state.modifiers = [m for m in state.modifiers if m.is_active(now)]
        return SimulationResult(
            seconds=elapsed,
            budget=gained_budget,
            knowledge=gained_knowledge,
            reputation=wallet.reputation - before[2],
            students=wallet.students - before[3],
            capped=now - start > self._balance.offline_cap_seconds,
        )
