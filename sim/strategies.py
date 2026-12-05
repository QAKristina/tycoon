"""Bot strategies - who runs the simulated university (Strategy pattern).

Every strategy gets the same legal actions from the engine and returns one
action id. The engine executes it with the normal validation, so a bot can never
cheat. Strategies are created by name with ``make_strategy`` so they can be
shipped to worker processes as plain strings.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

from app.ai.observation import build_observation
from app.ai.planner import PlannerConfig, RolloutPlanner
from app.ai.providers import GuardedRector, OllamaRector
from app.domain.models import GameState
from app.game.actions import EVENT, PURCHASE_KINDS, WAIT, LegalAction
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.engine import GameEngine


class Strategy(Protocol):
    name: str

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str: ...  # fmt: skip


def _price(action: LegalAction) -> float:
    return action.cost.budget + action.cost.knowledge


def _purchases(actions: list[LegalAction], single: bool = True) -> list[LegalAction]:
    """Valid purchases; ``single`` keeps only one-level steps (no +10 / milestone bulk)."""
    return [a for a in actions if a.kind in PURCHASE_KINDS and (a.levels == 1 or not single)]


def _calm_answer(actions: list[LegalAction]) -> str | None:
    """Cheapest answer to a pending crisis (usually the free default)."""
    answers = [a for a in actions if a.kind == EVENT]
    return min(answers, key=_price).id if answers else None


class RandomStrategy:
    """Picks any valid action, including waiting. The baseline every bot must beat."""

    name = "random"

    def __init__(self, seed: int) -> None:
        self._rng = random.Random(seed ^ 0x5EED)

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        return self._rng.choice(actions).id


class GreedyCheapest:
    """Always buys the cheapest thing it can afford. Surprisingly hard to beat."""

    name = "greedy-cheapest"

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        answer = _calm_answer(actions)
        if answer:
            return answer
        buys = _purchases(actions)
        return min(buys, key=_price).id if buys else WAIT


class CoffeeFirst:
    """A coffee machine whenever possible, then the cheapest thing. Caffeine is a strategy."""

    name = "coffee-first"

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        answer = _calm_answer(actions)
        if answer:
            return answer
        buys = _purchases(actions)
        coffee = [a for a in buys if a.target == "coffee_machine" or "espresso" in (a.target or "")]
        if coffee:
            return coffee[0].id
        return min(buys, key=_price).id if buys else WAIT


class ResearchRush:
    """Research and faculties first (permanent bonuses), everything else only if idle."""

    name = "research-rush"

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        answer = _calm_answer(actions)
        if answer:
            return answer
        buys = _purchases(actions)
        academic = [a for a in buys if a.category in ("research", "faculty")]
        if academic:
            return max(academic, key=_price).id
        return min(buys, key=_price).id if buys else WAIT


class MilestoneChaser:
    """Always pushes something to its next x2 milestone if it can; otherwise buys cheap."""

    name = "milestone-chaser"

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        answer = _calm_answer(actions)
        if answer:
            return answer
        jumps = [a for a in _purchases(actions, single=False) if a.reaches_milestone]
        if jumps:
            return min(jumps, key=_price).id
        buys = _purchases(actions)
        return min(buys, key=_price).id if buys else WAIT


class PlannerStrategy:
    """The AI Rector's planner: rollouts with the real engine, best score wins."""

    name = "rollout-planner"

    def __init__(self, seed: int, balance: Balance, catalog: Catalog,
                 config: PlannerConfig | None = None) -> None:  # fmt: skip
        cfg = config or SIM_PLANNER
        self.planner = RolloutPlanner(replace(cfg, seed=seed), balance, catalog)

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        everything = engine.legal_actions(state, now, include_invalid=True)
        ranked = self.planner.rank(state, now, everything)
        return ranked[0].action.id if ranked else WAIT


class LLMRectorStrategy:
    """The full AI Rector with a local language model (expensive: use small samples)."""

    name = "llm-rector"

    def __init__(self, seed: int, balance: Balance, catalog: Catalog, url: str, model: str,
                 timeout: float = 20.0) -> None:  # fmt: skip
        self.planner = RolloutPlanner(replace(SIM_PLANNER, seed=seed), balance, catalog)
        self.brain = GuardedRector(OllamaRector(url, model, timeout), timeout=timeout, cooldown=0)
        self.latencies: list[float] = []
        self.fallbacks = 0

    def choose(self, engine: GameEngine, state: GameState, now: float,
               actions: list[LegalAction]) -> str:  # fmt: skip
        started = time.perf_counter()
        everything = engine.legal_actions(state, now, include_invalid=True)
        ranked = self.planner.rank(state, now, everything)
        observation = build_observation(engine, state, now, ranked)
        guarded = self.brain.decide(observation)
        self.latencies.append((time.perf_counter() - started) * 1000)
        self.fallbacks += guarded.fallback_reason is not None
        return guarded.decision.action_id


STRATEGIES: tuple[str, ...] = (
    "random",
    "greedy-cheapest",
    "coffee-first",
    "research-rush",
    "milestone-chaser",
    "rollout-planner",
    "llm-rector",
)


SIM_PLANNER = PlannerConfig(rollouts=1, horizon=600, step=300, shortlist=5)


def make_strategy(
    name: str,
    seed: int,
    balance: Balance,
    catalog: Catalog,
    llm: tuple[str, str] = ("http://127.0.0.1:11434", "llama3.2:3b"),
    planner: PlannerConfig = SIM_PLANNER,
) -> Strategy:
    factories: dict[str, Callable[[], Strategy]] = {
        "random": lambda: RandomStrategy(seed),
        "greedy-cheapest": GreedyCheapest,
        "coffee-first": CoffeeFirst,
        "research-rush": ResearchRush,
        "milestone-chaser": MilestoneChaser,
        "rollout-planner": lambda: PlannerStrategy(seed, balance, catalog, planner),
        "llm-rector": lambda: LLMRectorStrategy(seed, balance, catalog, *llm),
    }
    if name not in factories:
        raise ValueError(f"Unknown strategy '{name}'. Choose from: {', '.join(STRATEGIES)}")
    return factories[name]()
