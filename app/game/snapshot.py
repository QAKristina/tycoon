"""Read models: what the browser is allowed to see.

The snapshot is computed entirely on the server (costs, affordability, rates,
locks), so the frontend is a pure view and cannot invent numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.enums import Category
from app.domain.errors import GameError
from app.domain.models import EventRecord, GameState, Stats, Wallet
from app.domain.values import Cost, Rates
from app.game.achievements import AchievementRegistry
from app.game.catalog import Catalog, ResearchBranch
from app.game.context import Notification
from app.game.production import ProductionCalculator
from app.game.progression import RankState, all_ranks, rank_state
from app.game.validation import PurchaseRequest, PurchaseValidator


@dataclass(frozen=True, slots=True)
class ItemView:
    id: str
    category: Category
    level: int
    max_level: int | None
    next_cost: Cost
    max_affordable: int
    affordable: bool
    unlocked: bool
    locked_reason: str | None
    production: Rates
    next_milestone: int | None
    milestone_cost: Cost | None = None  # exact price of all levels up to the next milestone
    ten_cost: Cost | None = None  # exact price of the next 10 levels (None if fewer remain)
    upkeep: float = 0.0  # €/s this item costs at its current level


@dataclass(frozen=True, slots=True)
class RankView:
    id: str
    title: str
    motto: str
    index: int
    total: int
    next_title: str | None
    next_students: float | None
    next_reputation: float | None
    progress: float


@dataclass(frozen=True, slots=True)
class ModifierView:
    label: str
    target: str
    factor: float
    remaining: float


@dataclass(frozen=True, slots=True)
class BranchView:
    name: str
    completed: int
    total: int


@dataclass(frozen=True, slots=True)
class GameSnapshot:
    player_id: str
    university_name: str
    server_time: float
    resources: Wallet
    rates: Rates
    click_value: float
    capacity: float
    happiness: float
    upkeep: float
    balance_profile: str
    rank: RankView
    items: list[ItemView]
    pending_event: EventRecord | None
    next_event_in: float
    events: list[EventRecord]
    achievements: dict[str, float]
    modifiers: list[ModifierView]
    research_branches: list[BranchView]
    stats: Stats
    notifications: list[Notification] = field(default_factory=list)


def _rank_view(state: GameState, current: RankState) -> RankView:
    nxt = current.next_rank()
    return RankView(
        id=current.rank_id.value,
        title=current.title,
        motto=current.motto,
        index=current.index,
        total=len(all_ranks()),
        next_title=nxt.title if nxt else None,
        next_students=nxt.requirement.students if nxt else None,
        next_reputation=nxt.requirement.reputation if nxt else None,
        progress=current.progress_to_next(state),
    )


def build_snapshot(
    state: GameState,
    now: float,
    catalog: Catalog,
    calculator: ProductionCalculator,
    availability: PurchaseValidator,
    achievements: AchievementRegistry,
    notifications: list[Notification],
) -> GameSnapshot:
    report = calculator.report(state, now)
    items: list[ItemView] = []
    for item in catalog:
        level = state.level(item.id)
        locked_reason: str | None = None
        try:
            availability.validate(PurchaseRequest(state, item, 1))
        except GameError as exc:
            locked_reason = exc.message
        maxed = item.max_level is not None and level >= item.max_level
        milestone = item.production_strategy.next_milestone(level)
        if maxed or (item.max_level is not None and milestone and milestone > item.max_level):
            milestone = None
        cost = item.cost_for(level, 1)
        affordable = locked_reason is None and state.wallet.can_afford(cost)
        max_affordable = 0
        if locked_reason is None:
            cap = 100 if item.max_level is None else item.max_level - level
            max_affordable = item.cost_strategy.max_affordable(
                item.base_cost, level, state.wallet, cap
            )
        items.append(
            ItemView(
                id=item.id,
                category=item.category,
                level=level,
                max_level=item.max_level,
                next_cost=cost,
                max_affordable=max_affordable,
                affordable=affordable,
                unlocked=locked_reason is None or maxed,
                locked_reason=locked_reason,
                production=report.by_source.get(item.id, Rates()),
                next_milestone=milestone,
                milestone_cost=item.cost_for(level, milestone - level) if milestone else None,
                upkeep=item.upkeep * level,
                ten_cost=item.cost_for(level, 10)
                if level and (item.max_level is None or item.max_level - level >= 10)
                else None,
            )
        )

    tree: ResearchBranch = catalog.research_tree()
    branches = [
        BranchView(child.name, child.completed(state.items), child.total())
        for child in tree.children
        if isinstance(child, ResearchBranch)
    ]
    history = list(state.iter_history())
    return GameSnapshot(
        player_id=state.player_id,
        university_name=state.university_name,
        server_time=now,
        resources=state.wallet,
        rates=report.total,
        click_value=report.click_value,
        capacity=report.capacity,
        happiness=report.happiness,
        upkeep=report.upkeep,
        balance_profile=calculator.balance.profile,
        rank=_rank_view(state, rank_state(state.rank)),
        items=items,
        pending_event=state.pending_event,
        next_event_in=max(0.0, state.next_event_at - now),
        events=history,
        achievements={
            a.id: state.achievements[a.id] for a in achievements if a.id in state.achievements
        },
        modifiers=[
            ModifierView(m.label, m.target, m.factor, m.expires_at - now)
            for m in state.active_modifiers(now)
        ],
        research_branches=branches,
        stats=state.stats,
        notifications=list(notifications),
    )
