"""The AI Rector's thinking step and its decision cadence (no I/O except the provider)."""

from __future__ import annotations

import time
from dataclasses import dataclass

from app.ai.observation import Observation, build_observation
from app.ai.planner import RolloutPlanner
from app.ai.providers import GuardedDecision, GuardedRector
from app.domain.models import GameState
from app.game.actions import EVENT
from app.game.engine import GameEngine


@dataclass(frozen=True, slots=True)
class RectorTurn:
    observation: Observation
    guarded: GuardedDecision
    next_cost: float | None  # budget needed for the next not-yet-affordable purchase
    think_ms: float = 0.0  # planner rollouts + language model, end to end


class AIRector:
    """Observation -> planner -> provider. Works on a *copy* of the game state."""

    def __init__(
        self, engine: GameEngine, planner: RolloutPlanner, brain: GuardedRector, top_n: int = 6
    ) -> None:
        self.engine = engine
        self.planner = planner
        self.brain = brain
        self.top_n = top_n

    def think(self, state: GameState, now: float) -> RectorTurn:
        started = time.perf_counter()
        actions = self.engine.legal_actions(state, now, include_invalid=True)
        if state.pending_event is not None:
            # A crisis comes first: the Rector must pick one of the answers (ignoring it
            # would apply the default, usually bad, outcome).
            answers = [a for a in actions if a.kind == EVENT and a.valid]
            if answers:
                actions = answers
        ranked = self.planner.rank(state, now, actions)
        observation = build_observation(self.engine, state, now, ranked, self.top_n)
        guarded = self.brain.decide(observation)
        waiting_for = [a.cost.budget for a in actions if a.blocked_by_cost and a.cost.budget]
        think_ms = round((time.perf_counter() - started) * 1000, 1)
        return RectorTurn(observation, guarded, min(waiting_for, default=None), think_ms)


@dataclass(slots=True)
class RectorMemory:
    """What the cadence remembers about the previous decision of one university."""

    game_time: float
    rank: str
    event_id: str | None
    budget: float
    next_cost: float | None


class DecisionCadence:
    """When should the Rector think? Every ``interval`` game-seconds, or right away when
    a crisis needs an answer, after a promotion, or when the budget has grown past the
    price of the next purchase. Never on every tick."""

    def __init__(self, interval: float = 25.0) -> None:
        self.interval = interval

    def reason(self, memory: RectorMemory | None, state: GameState, now: float) -> str | None:
        if memory is None:
            return "first look"
        pending = state.pending_event
        if pending is not None and pending.id != memory.event_id:
            return "crisis"
        if state.rank.value != memory.rank:
            return "promotion"
        cost = memory.next_cost
        if cost is not None and memory.budget < cost <= state.wallet.budget:
            return "budget"
        if now - memory.game_time >= self.interval:
            return "routine"
        return None

    @staticmethod
    def remember(state: GameState, now: float, turn: RectorTurn) -> RectorMemory:
        pending = state.pending_event
        return RectorMemory(
            game_time=now,
            rank=state.rank.value,
            event_id=pending.id if pending else None,
            budget=state.wallet.budget,
            next_cost=turn.next_cost,
        )
