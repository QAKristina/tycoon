"""RolloutPlanner: look-ahead search with the real engine (no language model).

For every candidate action the planner copies the state, applies the action and
lets the game run for ``horizon`` seconds (doing nothing else). It repeats this
``rollouts`` times with different random futures (events!) and compares the
average outcome with simply waiting. The same random futures are used for every
candidate ("common random numbers"), so differences come from the action, not
from luck. All numbers shown to a language model come from here.
"""

from __future__ import annotations

import copy
import math
import threading
from dataclasses import dataclass

from app.domain.models import GameState
from app.game.actions import EVENT, WAIT, LegalAction
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.engine import GameEngine
from app.game.factory import default_catalog, headless_balance
from app.game.progression import rank_state
from app.game.rng import SeededRandom


@dataclass(frozen=True, slots=True)
class PlannerConfig:
    horizon: float = 600.0  # look 10 game-minutes ahead
    step: float = 60.0  # simulation step inside a rollout
    rollouts: int = 4  # random futures per candidate
    shortlist: int = 8  # how many purchases are simulated (plus event answers and wait)
    seed: int = 1234
    # Weighted objective
    w_rank: float = 10.0  # one whole rank = 10 points
    w_wealth: float = 1.0  # log10 of money + knowledge (+ future income)
    w_reputation: float = 0.5
    w_students: float = 0.5


@dataclass(frozen=True, slots=True)
class Outcome:
    score: float
    budget: float
    budget_rate: float
    knowledge_rate: float
    rank_progress: float


@dataclass(frozen=True, slots=True)
class ScoredAction:
    action: LegalAction
    score: float  # mean objective improvement over waiting (0 for "wait")
    budget_delta: float  # € after the horizon, compared with waiting
    budget_rate_pct: float  # €/s change in %, compared with waiting
    knowledge_rate_pct: float  # KP/s change in %
    rank_progress_delta: float  # in ranks (0.1 = 10% of a rank)


def _pct(new: float, old: float) -> float:
    if old <= 1e-9:
        return 100.0 if new > 1e-9 else 0.0
    return (new - old) / old * 100.0


class RolloutPlanner:
    def __init__(
        self,
        config: PlannerConfig | None = None,
        balance: Balance | None = None,
        catalog: Catalog | None = None,
    ) -> None:
        self.config = config or PlannerConfig()
        self._engine = GameEngine(
            catalog or default_catalog(),
            headless_balance(self.config.step, balance),
            SeededRandom(self.config.seed),
        )
        # The rollout engine swaps its random source per rollout: one planning at a time.
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public

    def rank(self, state: GameState, now: float, actions: list[LegalAction]) -> list[ScoredAction]:
        """Score candidate actions, best first. ``state`` must be synced to ``now``."""
        with self._lock:
            return self._rank(state, now, actions)

    def _rank(
        self, state: GameState, now: float, actions: list[LegalAction]
    ) -> list[ScoredAction]:
        candidates = self.shortlist(actions)
        seeds = [self._seed(now, i) for i in range(self.config.rollouts)]
        baseline = [self._rollout(state, now, None, seed) for seed in seeds]
        base = _mean_outcome(baseline)

        scored: list[ScoredAction] = []
        for action in candidates:
            if action.id == WAIT:
                scored.append(ScoredAction(action, 0.0, 0.0, 0.0, 0.0, 0.0))
                continue
            results = [self._rollout(state, now, action.id, seed) for seed in seeds]
            mean = _mean_outcome(results)
            scored.append(
                ScoredAction(
                    action=action,
                    score=mean.score - base.score,
                    budget_delta=mean.budget - base.budget,
                    budget_rate_pct=_pct(mean.budget_rate, base.budget_rate),
                    knowledge_rate_pct=_pct(mean.knowledge_rate, base.knowledge_rate),
                    rank_progress_delta=mean.rank_progress - base.rank_progress,
                )
            )
        scored.sort(key=lambda s: s.score, reverse=True)
        return scored

    def shortlist(self, actions: list[LegalAction]) -> list[LegalAction]:
        """Event answers, wait, the biggest affordable investments and the two cheapest."""
        valid = [a for a in actions if a.valid]
        fixed = [a for a in valid if a.kind in (EVENT, WAIT)]
        buys = sorted(
            (a for a in valid if a.kind not in (EVENT, WAIT)),
            key=lambda a: a.cost.budget + a.cost.knowledge,
        )
        if len(buys) > self.config.shortlist:
            big = buys[-(self.config.shortlist - 2) :]
            buys = buys[:2] + big
        return fixed + buys

    def value(self, state: GameState, now: float) -> Outcome:
        """The weighted objective of a game state."""
        c = self.config
        rates = self._engine.calculator.rates(state, now)
        rank = rank_state(state.rank)
        progress = rank.index + rank.progress_to_next(state)
        w = state.wallet
        wealth = w.budget + w.knowledge + c.horizon * (rates.budget + rates.knowledge)
        score = (
            c.w_rank * progress
            + c.w_wealth * math.log10(1.0 + max(0.0, wealth))
            + c.w_reputation * math.log10(1.0 + w.reputation)
            + c.w_students * math.log10(1.0 + w.students)
        )
        return Outcome(score, w.budget, rates.budget, rates.knowledge, progress)

    # ------------------------------------------------------------------ internals

    def _seed(self, now: float, i: int) -> int:
        return (self.config.seed * 1_000_003 + i * 7_919 + int(now)) & 0x7FFFFFFF

    def _rollout(self, state: GameState, now: float, action_id: str | None, seed: int) -> Outcome:
        engine = self._engine
        engine.use_random(SeededRandom(seed))
        sim = copy.deepcopy(state)
        sim.last_tick_at = min(sim.last_tick_at, now)
        if action_id is not None:
            engine.apply(sim, action_id, now)
        t, end = now, now + self.config.horizon
        while t < end:
            t = min(end, t + self.config.step)
            engine.sync(sim, t)
        return self.value(sim, end)


def _mean_outcome(results: list[Outcome]) -> Outcome:
    n = len(results)
    return Outcome(
        score=sum(r.score for r in results) / n,
        budget=sum(r.budget for r in results) / n,
        budget_rate=sum(r.budget_rate for r in results) / n,
        knowledge_rate=sum(r.knowledge_rate for r in results) / n,
        rank_progress=sum(r.rank_progress for r in results) / n,
    )
