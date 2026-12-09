"""What the AI Rector sees: observation v2, built on the server from the engine.

Compact (measured ~750 tokens early, ~1,100 on a busy campus): built items with their levels, the next locked items,
active crises and at most ``top_n`` legal actions ranked by the planner, plus
"wait", every affordable answer to a pending crisis and "save up" options. All
numbers - costs, projections, ``time_to_afford_s`` - are computed here in Python;
the language model never does arithmetic.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from app.ai.planner import ScoredAction, time_to_afford
from app.ai.schemas import (
    OBSERVATION_VERSION,
    ActiveEvent,
    Amount,
    BuiltItem,
    LockedItem,
    ObservationV2,
    ObservedAction,
    PendingChoice,
    PerSecond,
    Production,
    Projection,
    RankInfo,
    Resources,
)
from app.domain.enums import Category
from app.domain.models import GameState
from app.domain.values import Cost, Rates
from app.game.actions import EVENT, WAIT
from app.game.engine import GameEngine
from app.game.progression import rank_state

SECONDS_PER_DAY = 600.0  # one "university day" in the diary = 10 game-minutes
MAX_LOCKED = 4


@dataclass(frozen=True, slots=True)
class Observation:
    payload: dict[str, Any]
    ranked: list[ScoredAction]
    day: int
    legal_ids: frozenset[str] = field(default_factory=frozenset)

    @property
    def text(self) -> str:
        return json.dumps(self.payload, separators=(",", ":"), ensure_ascii=False)

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]

    def scored(self, action_id: str) -> ScoredAction | None:
        return next((s for s in self.ranked if s.action.id == action_id), None)


def university_day(state: GameState, now: float) -> int:
    return 1 + int(max(0.0, now - state.created_at) // SECONDS_PER_DAY)


def _r(value: float) -> float:
    return round(value) if abs(value) >= 10 else round(value, 2)


def _amount(cost: Cost) -> Amount | None:
    if cost.is_free:
        return None
    return Amount(budget=_r(cost.budget) or None, kp=_r(cost.knowledge) or None)


def _production(rates: Rates) -> Production | None:
    if not (rates.budget or rates.knowledge or rates.reputation):
        return None
    return Production(
        budget=_r(rates.budget) or None,
        kp=_r(rates.knowledge) or None,
        reputation=_r(rates.reputation) or None,
    )


def build_observation(
    engine: GameEngine,
    state: GameState,
    now: float,
    ranked: list[ScoredAction],
    top_n: int = 5,
) -> Observation:
    report = engine.calculator.report(state, now)
    rank = rank_state(state.rank)
    nxt = rank.next_rank()
    w = state.wallet

    # ------------------------------------------------------------------ actions
    must_show = [s for s in ranked if s.action.kind in (EVENT, WAIT)]
    buys = [s for s in ranked if s.action.kind not in (EVENT, WAIT)]
    shown = sorted(must_show + buys[:top_n], key=lambda s: s.score, reverse=True)
    actions = []
    for s in shown:
        a = s.action
        wait_s = time_to_afford(a.cost, w, report.total)
        actions.append(
            ObservedAction(
                id=a.id,
                what=a.label,
                cost=_amount(a.cost),
                reaches_milestone=a.reaches_milestone or None,
                projected_10min=Projection(
                    score=round(s.score, 2) or None,
                    budget=_r(s.budget_delta) or None,
                    kp_pct=round(s.knowledge_rate_pct) or None,
                    budget_pct=round(s.budget_rate_pct) or None,
                    rank_progress_pct=round(s.rank_progress_delta * 100) or None,
                ),
                time_to_afford_s=None if a.valid or wait_s is None else round(wait_s),
            )
        )

    # ------------------------------------------------------------------ items
    buildings: list[BuiltItem] = []
    staff: list[BuiltItem] = []
    faculties: list[BuiltItem] = []
    locked: list[LockedItem] = []
    research_done = 0
    for item in engine.catalog:
        level = state.level(item.id)
        if level == 0:
            if item.required_rank.order > state.rank.order and len(locked) < MAX_LOCKED:
                locked.append(
                    LockedItem(id=item.id, unlock=f"rank {rank_state(item.required_rank).title}")
                )
            continue
        if item.category is Category.RESEARCH:
            research_done += 1
            continue
        entry = BuiltItem(
            id=item.id,
            level=level,
            max_level=item.max_level,
            next_milestone=item.production_strategy.next_milestone(level),
            prod_per_s=_production(report.by_source.get(item.id, Rates())),
            upkeep_per_s=_r(item.upkeep * level) or None,
            # Prices are listed once, in legal_actions (keeps the observation small).
        )
        {Category.BUILDING: buildings, Category.STAFF: staff}.get(item.category, faculties).append(
            entry
        )

    missing: dict[str, float] = {}
    if nxt is not None:
        if w.students < nxt.requirement.students:
            missing["students"] = _r(nxt.requirement.students - w.students)
        if w.reputation < nxt.requirement.reputation:
            missing["reputation"] = _r(nxt.requirement.reputation - w.reputation)

    pending = state.pending_event
    attraction = report.total.attraction if w.students < report.capacity else 0.0
    observation = ObservationV2(
        observation_version=OBSERVATION_VERSION,
        balance_profile=engine.balance.profile,
        day=university_day(state, now),
        rank=RankInfo(
            current=rank.title,
            next=nxt.title if nxt else None,
            progress_pct=round(rank.progress_to_next(state) * 100),
            requirements_missing=missing,
        ),
        resources=Resources(
            budget=_r(w.budget),
            kp=_r(w.knowledge),
            students=_r(w.students),
            student_capacity=_r(report.capacity),
            reputation=_r(w.reputation),
            happiness=round(report.happiness, 2),
        ),
        per_second=PerSecond(
            budget=_r(report.total.budget),
            kp=_r(report.total.knowledge),
            reputation=_r(report.total.reputation),
            students=_r(attraction),
            staff_upkeep=-_r(report.upkeep),
        ),
        buildings=buildings,
        staff=staff,
        faculties=faculties,
        research_done=research_done,
        locked=locked,
        active_events=[
            ActiveEvent(
                label=m.label,
                remaining_s=round(m.expires_at - now),
                effect=f"{m.target} x{m.factor:g}",
            )
            for m in state.active_modifiers(now)
        ],
        pending_choice=None
        if pending is None
        else PendingChoice(title=pending.title, description=pending.description),
        legal_actions=actions,
    )
    payload = observation.model_dump(exclude_none=True)
    payload["pending_choice"] = payload.get("pending_choice")  # always present (null = no crisis)
    return Observation(
        payload=payload,
        ranked=shown,
        day=payload["day"],
        legal_ids=frozenset(s.action.id for s in shown),
    )


def validate_observation(payload: dict[str, Any]) -> ObservationV2:
    """Re-validate a payload (tests, logs). Unknown or old versions fail loudly."""
    return ObservationV2.model_validate(payload)
