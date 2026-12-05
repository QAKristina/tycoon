"""Player actions as objects (Command pattern).

Every player action - clicking, buying, responding to an event - is a
``Command``. ``Command.execute`` is a **Template Method**: it always runs
``validate`` -> ``perform`` and returns a ``CommandResult``; subclasses fill in
the steps. Because actions are objects, the service layer can treat them
uniformly (idempotency by request id, locking, persistence).
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from app.domain.enums import Topic
from app.domain.errors import InvalidQuantity
from app.game.balance import Balance
from app.game.catalog import Catalog, CatalogItem
from app.game.context import GameContext
from app.game.events import EventEngine
from app.game.observer import EventBus
from app.game.production import ProductionCalculator
from app.game.validation import MAX_QUANTITY_PER_PURCHASE, PurchaseRequest, PurchaseValidator

MAX_CLICKS_PER_REQUEST = 200
Quantity = int | Literal["max", "milestone"]  # levels to add in one purchase


@dataclass(frozen=True, slots=True)
class CommandResult:
    message: str
    data: dict[str, Any] = field(default_factory=dict)


class Command(ABC):
    def execute(self, ctx: GameContext) -> CommandResult:
        self.validate(ctx)
        return self.perform(ctx)

    def validate(self, ctx: GameContext) -> None:  # noqa: B027 - optional hook
        """Raise a GameError if the command is not allowed. Default: always allowed."""

    @abstractmethod
    def perform(self, ctx: GameContext) -> CommandResult:
        """Apply the command to ``ctx.state``."""


class ClickCommand(Command):
    """Approve N administrative documents (the clicks are batched by the browser)."""

    def __init__(
        self, calculator: ProductionCalculator, bus: EventBus, balance: Balance, count: int
    ) -> None:
        self._calculator = calculator
        self._bus = bus
        self._balance = balance
        self._count = count

    def validate(self, ctx: GameContext) -> None:
        if not 1 <= self._count <= MAX_CLICKS_PER_REQUEST:
            raise InvalidQuantity(f"Click batches must contain 1-{MAX_CLICKS_PER_REQUEST} clicks.")

    def perform(self, ctx: GameContext) -> CommandResult:
        state = ctx.state
        # Token bucket: an auto-clicker cannot exceed max_clicks_per_second on average.
        accepted = min(self._count, math.floor(state.click_tokens))
        state.click_tokens -= accepted
        value = self._calculator.report(state, ctx.now).click_value
        earned = value * accepted
        state.wallet.budget += earned
        state.stats.lifetime_budget += earned
        state.stats.total_clicks += accepted
        self._bus.publish(Topic.CLICKED, ctx, clicks=accepted)
        self._bus.publish(Topic.RESOURCES_CHANGED, ctx)
        return CommandResult(
            f"Approved {accepted} document(s).",
            {"accepted": accepted, "rejected": self._count - accepted, "earned": earned},
        )


class PurchaseCommand(Command):
    def __init__(
        self,
        catalog: Catalog,
        chain: PurchaseValidator,
        bus: EventBus,
        item_id: str,
        quantity: Quantity,
    ) -> None:
        self._catalog = catalog
        self._chain = chain
        self._bus = bus
        self._item_id = item_id
        self._quantity = quantity
        self._request: PurchaseRequest | None = None

    def validate(self, ctx: GameContext) -> None:
        item = self._catalog.get(self._item_id)  # raises UnknownItem
        quantity = self._resolve_quantity(ctx, item)
        request = PurchaseRequest(ctx.state, item, quantity)
        self._chain.validate(request)
        self._request = request

    def _resolve_quantity(self, ctx: GameContext, item: CatalogItem) -> int:
        owned = ctx.state.level(item.id)
        if self._quantity == "milestone":
            # Up to the next x2 milestone (the exact geometric sum is charged).
            target = item.production_strategy.next_milestone(owned)
            return max(1, (target or owned + 1) - owned)
        if self._quantity != "max":
            return self._quantity
        cap = MAX_QUANTITY_PER_PURCHASE
        if item.max_level is not None:
            cap = min(cap, max(0, item.max_level - owned))
        affordable = item.cost_strategy.max_affordable(item.base_cost, owned, ctx.state.wallet, cap)
        return max(1, affordable)  # 1 -> lets the chain produce a helpful error

    def perform(self, ctx: GameContext) -> CommandResult:
        if self._request is None:  # pragma: no cover - execute() always validates first
            raise RuntimeError("validate() must run before perform()")
        request = self._request
        ctx.state.wallet.pay(request.cost)
        ctx.state.items[request.item.id] = request.owned + request.quantity
        self._bus.publish(
            Topic.ITEM_PURCHASED, ctx, item=request.item.id, quantity=request.quantity
        )
        return CommandResult(
            f"Purchased {request.quantity} x {request.item.name}.",
            {"item_id": request.item.id, "quantity": request.quantity},
        )


class ResolveEventCommand(Command):
    def __init__(self, events: EventEngine, event_id: str, choice_id: str) -> None:
        self._events = events
        self._event_id = event_id
        self._choice_id = choice_id

    def perform(self, ctx: GameContext) -> CommandResult:
        record = self._events.resolve(ctx, self._event_id, self._choice_id)
        return CommandResult(record.outcome or "Done.", {"event_id": record.id})
