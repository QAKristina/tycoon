"""The game engine (Facade).

``GameEngine`` hides the catalog, production calculator, simulator, event
engine, observers and validation chains behind five simple methods. The
service and API layers only ever talk to this class. The engine itself is pure:
it receives a ``GameState`` and a timestamp and mutates the state in memory -
no database, no HTTP, which makes it trivial to unit test.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.domain.enums import Topic
from app.domain.interfaces import RandomSource
from app.domain.models import GameState
from app.game.achievements import ACHIEVEMENTS, AchievementRegistry, AchievementTracker
from app.game.balance import Balance
from app.game.builders import starting_university
from app.game.catalog import Catalog
from app.game.commands import (
    ClickCommand,
    Command,
    CommandResult,
    PurchaseCommand,
    ResolveEventCommand,
)
from app.game.context import GameContext, Notification
from app.game.event_data import EVENTS
from app.game.events import EventEngine, EventRegistry
from app.game.observer import EventBus
from app.game.production import ProductionCalculator
from app.game.progression import ProgressionTracker
from app.game.simulation import Simulator
from app.game.snapshot import GameSnapshot, build_snapshot
from app.game.validation import build_purchase_chain

OFFLINE_REPORT_THRESHOLD = 60.0  # seconds away before we show "while you were away..."


@dataclass(frozen=True, slots=True)
class ActionOutcome:
    result: CommandResult
    notifications: list[Notification]


class GameEngine:
    def __init__(
        self,
        catalog: Catalog,
        balance: Balance,
        rng: RandomSource,
        events: EventRegistry = EVENTS,
        achievements: AchievementRegistry = ACHIEVEMENTS,
    ) -> None:
        self.catalog = catalog
        self.balance = balance
        self.bus = EventBus()
        self.calculator = ProductionCalculator(catalog, balance)
        self.simulator = Simulator(self.calculator, balance)
        self.events = EventEngine(events, catalog, self.calculator, balance, rng, self.bus)
        self.achievements = achievements
        # Observers: they react to facts published by commands and events.
        self._progression = ProgressionTracker(self.bus)
        self._achievement_tracker = AchievementTracker(self.bus, achievements)
        self._purchase_chain = build_purchase_chain(catalog)
        self._availability_chain = build_purchase_chain(catalog, check_affordability=False)

    # ------------------------------------------------------------------ lifecycle

    def new_game(self, player_id: str, name: str, now: float) -> GameState:
        state = starting_university(player_id, name, now, self.balance.starting_budget)
        state.click_tokens = self.balance.click_burst
        return state

    def sync(self, state: GameState, now: float) -> GameContext:
        """Bring the state up to ``now``: production, events, promotions, achievements."""
        ctx = GameContext(state, now)
        result = self.simulator.advance(state, now)
        if result.seconds >= OFFLINE_REPORT_THRESHOLD:
            capped = " (offline earnings are capped at 8 hours)" if result.capped else ""
            ctx.notify(
                "offline",
                "Welcome back, chief!",
                f"While you were away the university earned €{result.budget:,.0f}, "
                f"{result.knowledge:,.0f} KP and {result.students:,.0f} new students{capped}.",
                "🌙",
            )
        self.events.expire_overdue(ctx)
        self.events.maybe_trigger(ctx)
        # Production changed the wallet: let observers promote / unlock achievements.
        self.bus.publish(Topic.RESOURCES_CHANGED, ctx)
        return ctx

    # ------------------------------------------------------------------ actions

    def click(self, state: GameState, count: int, now: float) -> ActionOutcome:
        return self._run(state, now, ClickCommand(self.calculator, self.bus, self.balance, count))

    def purchase(
        self, state: GameState, item_id: str, quantity: int | Literal["max"], now: float
    ) -> ActionOutcome:
        command = PurchaseCommand(self.catalog, self._purchase_chain, self.bus, item_id, quantity)
        return self._run(state, now, command)

    def resolve_event(
        self, state: GameState, event_id: str, choice_id: str, now: float
    ) -> ActionOutcome:
        return self._run(state, now, ResolveEventCommand(self.events, event_id, choice_id))

    def _run(self, state: GameState, now: float, command: Command) -> ActionOutcome:
        ctx = self.sync(state, now)
        result = command.execute(ctx)
        return ActionOutcome(result, ctx.notifications)

    # ------------------------------------------------------------------ queries

    def snapshot(
        self, state: GameState, now: float, notifications: list[Notification] | None = None
    ) -> GameSnapshot:
        return build_snapshot(
            state,
            now,
            self.catalog,
            self.calculator,
            self._availability_chain,
            self.achievements,
            notifications or [],
        )
