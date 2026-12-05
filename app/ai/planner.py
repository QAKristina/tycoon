"""RolloutPlanner: look-ahead search with the real engine (no language model).

For every candidate action the planner copies the state, applies the action and
lets the game run for ``horizon`` seconds (doing nothing else). It repeats this
``rollouts`` times with different random futures (events!) and compares the
average outcome with simply waiting. The same random futures are used for every
candidate ("common random numbers"), so differences come from the action, not
from luck. All numbers shown to a language model come from here.
"""

from __future__ import annotations

import contextlib
import copy
import math
import threading
from dataclasses import dataclass

from app.domain.errors import GameError
from app.domain.models import GameState, Wallet
from app.domain.values import Cost, Rates
from app.game.actions import EVENT, PURCHASE_KINDS, WAIT, LegalAction
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.engine import GameEngine
from app.game.factory import default_catalog, headless_balance
from app.game.progression import rank_state
from app.game.rng import SeededRandom


@dataclass(frozen=True, slots=True)
class PlannerConfig:
    horizon: float = 600.0  # simulate 10 game-minutes ahead ...
    future: float = 3600.0  # ... and value the income rate after that for another hour
    step: float = 60.0  # simulation step inside a rollout
    rollouts: int = 4  # random futures per candidate
    shortlist: int = 8  # how many purchases are simulated (plus event answers and wait)
    base_policy_buys: int = 3  # purchases per rollout step by the greedy base policy
    save_goals: int = 2  # "save up for X" options considered (X affordable within horizon/2)
    seed: int = 1234
    # Weighted objective
    w_rank: float = 10.0  # one whole rank = 10 points
    w_wealth: float = 1.0  # log10 of money + knowledge (+ future income)
    kp_value: float = 0.02  # one Knowledge Point is worth this many € (tuned with sim/)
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
        """Score candidate actions, best first. ``state`` must be synced to ``now``.
        Invalid actions in ``actions`` are ignored."""
        with self._lock:
            return self._rank(state, now, actions)

    def _rank(self, state: GameState, now: float, actions: list[LegalAction]) -> list[ScoredAction]:
        candidates = self.shortlist(actions)
        seeds = [self._seed(now, i) for i in range(self.config.rollouts)]
        baseline = [self._rollout(state, now, None, seed) for seed in seeds]
        base = _mean_outcome(baseline)

        scored: list[ScoredAction] = []
        for action in candidates:
            # "wait" really means idle until the next decision: no purchases in the first step.
            first = None if action.id == WAIT else action.id
            idle = action.id == WAIT
            results = [self._rollout(state, now, first, seed, idle_first=idle) for seed in seeds]
            scored.append(self._score(action, _mean_outcome(results), base))
        # "Save up for X": wait (buy nothing) until X is affordable, then buy it.
        for goal in self.save_goals(state, now, actions):
            results = [self._rollout(state, now, None, seed, goal=goal.id) for seed in seeds]
            scored.append(self._score(goal, _mean_outcome(results), base))
        scored.sort(key=lambda s: s.score, reverse=True)
        return scored

    def save_goals(
        self, state: GameState, now: float, actions: list[LegalAction]
    ) -> list[LegalAction]:
        """Unaffordable purchases that become affordable within the horizon (cheapest first)."""
        rates = self._engine.calculator.rates(state, now)
        goals = [
            a
            for a in actions
            if a.blocked_by_cost
            and a.kind in PURCHASE_KINDS
            and (t := time_to_afford(a.cost, state.wallet, rates)) is not None
            and t <= self.config.horizon / 2
        ]
        goals.sort(key=lambda a: a.cost.budget + a.cost.knowledge)
        return goals[: self.config.save_goals]

    @staticmethod
    def _score(action: LegalAction, mean: Outcome, base: Outcome) -> ScoredAction:
        return ScoredAction(
            action=action,
            score=mean.score - base.score,
            budget_delta=mean.budget - base.budget,
            budget_rate_pct=_pct(mean.budget_rate, base.budget_rate),
            knowledge_rate_pct=_pct(mean.knowledge_rate, base.knowledge_rate),
            rank_progress_delta=mean.rank_progress - base.rank_progress,
        )

    def shortlist(self, actions: list[LegalAction]) -> list[LegalAction]:
        """Event answers, wait, the biggest affordable investments, the two cheapest and
        up to two upgrades that reach a x2 milestone."""
        valid = [a for a in actions if a.valid]
        fixed = [a for a in valid if a.kind in (EVENT, WAIT)]
        buys = sorted(
            (a for a in valid if a.kind in PURCHASE_KINDS),
            key=lambda a: a.cost.budget + a.cost.knowledge,
        )
        if len(buys) > self.config.shortlist:
            big = buys[-(self.config.shortlist - 2) :]
            milestones = [a for a in buys if a.reaches_milestone and a not in big][-2:]
            buys = list(dict.fromkeys([*buys[:2], *milestones, *big]))
        return fixed + buys

    def value(self, state: GameState, now: float) -> Outcome:
        """The weighted objective of a game state."""
        c = self.config
        rates = self._engine.calculator.rates(state, now)
        rank = rank_state(state.rank)
        progress = rank.index + rank.progress_to_next(state)
        w = state.wallet
        money = w.budget + c.future * rates.budget
        knowledge = w.knowledge + c.future * rates.knowledge
        wealth = money + c.kp_value * knowledge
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

    def _rollout(
        self,
        state: GameState,
        now: float,
        action_id: str | None,
        seed: int,
        *,
        idle_first: bool = False,
        goal: str | None = None,
    ) -> Outcome:
        """Copy the state, take the action, then play ``horizon`` seconds with the base policy.

        Without an action this is the reference future every candidate is compared with."""
        engine = self._engine
        engine.use_random(SeededRandom(seed))
        sim = copy.deepcopy(state)
        sim.last_tick_at = min(sim.last_tick_at, now)
        if action_id is not None:
            try:
                engine.apply(sim, action_id, now)
            except GameError:
                # In this imagined future a crisis emptied the wallet first: the action is
                # not possible here, so it scores as badly as possible.
                return Outcome(-1e9, 0.0, 0.0, 0.0, 0.0)
        t, end = now, now + self.config.horizon
        while t < end:
            t = min(end, t + self.config.step)
            engine.sync(sim, t)
            if goal is not None:  # saving up: buy nothing else until the goal is bought
                with contextlib.suppress(GameError):
                    engine.apply(sim, goal, t)
                    goal = None
                continue
            if idle_first:
                idle_first = False
                continue
            self._base_policy(sim, t)
        return self.value(sim, end)

    def _base_policy(self, sim: GameState, now: float) -> None:
        """What happens after the first action: a simple greedy player buys the cheapest
        things (a "rollout algorithm" can only improve on its base policy)."""
        for _ in range(self.config.base_policy_buys):
            actions = self._engine.legal_actions(sim, now, bulk=False)
            buys = [a for a in actions if a.kind in PURCHASE_KINDS]
            if not buys:
                return
            cheapest = min(buys, key=lambda a: a.cost.budget + a.cost.knowledge)
            try:
                self._engine.apply(sim, cheapest.id, now)
            except GameError:
                return


def _mean_outcome(results: list[Outcome]) -> Outcome:
    n = len(results)
    return Outcome(
        score=sum(r.score for r in results) / n,
        budget=sum(r.budget for r in results) / n,
        budget_rate=sum(r.budget_rate for r in results) / n,
        knowledge_rate=sum(r.knowledge_rate for r in results) / n,
        rank_progress=sum(r.rank_progress for r in results) / n,
    )


def time_to_afford(cost: Cost, wallet: Wallet, rates: Rates) -> float | None:
    """Seconds until ``cost`` is affordable at the current income (None = never)."""
    waits = []
    for need, have, rate in (
        (cost.budget, wallet.budget, rates.budget),
        (cost.knowledge, wallet.knowledge, rates.knowledge),
    ):
        missing = need - have
        if missing <= 0:
            continue
        if rate <= 0:
            return None
        waits.append(missing / rate)
    return max(waits, default=0.0)
