"""Purchase validation (Chain of Responsibility).

A purchase request passes through a chain of small validators. Each one checks
exactly one rule and either raises a ``GameError`` or hands the request to the
next validator. The same chain *without* the affordability check is reused by
the UI to explain why an item is still locked.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import cached_property

from app.domain.errors import InsufficientResources, InvalidQuantity, ItemLocked, MaxLevelReached
from app.domain.models import GameState
from app.domain.values import Cost
from app.game.catalog import Catalog, CatalogItem
from app.game.progression import rank_state

MAX_QUANTITY_PER_PURCHASE = 100


@dataclass
class PurchaseRequest:
    state: GameState
    item: CatalogItem
    quantity: int

    @property
    def owned(self) -> int:
        return self.state.level(self.item.id)

    @cached_property
    def cost(self) -> Cost:
        return self.item.cost_for(self.owned, self.quantity)


class PurchaseValidator(ABC):
    def __init__(self) -> None:
        self._next: PurchaseValidator | None = None

    def then(self, validator: PurchaseValidator) -> PurchaseValidator:
        """Attach the next link and return it, so chains read left to right."""
        self._next = validator
        return validator

    def validate(self, request: PurchaseRequest) -> None:
        self.check(request)
        if self._next is not None:
            self._next.validate(request)

    @abstractmethod
    def check(self, request: PurchaseRequest) -> None:
        """Raise a GameError if this rule is violated."""


class QuantityValidator(PurchaseValidator):
    def check(self, request: PurchaseRequest) -> None:
        if not 1 <= request.quantity <= MAX_QUANTITY_PER_PURCHASE:
            raise InvalidQuantity(f"You can buy between 1 and {MAX_QUANTITY_PER_PURCHASE} at once.")


class RankValidator(PurchaseValidator):
    def check(self, request: PurchaseRequest) -> None:
        required = request.item.required_rank
        if request.state.rank.order < required.order:
            raise ItemLocked(f"Requires the rank of {rank_state(required).title}.")


class PrerequisiteValidator(PurchaseValidator):
    def __init__(self, catalog: Catalog) -> None:
        super().__init__()
        self._catalog = catalog

    def check(self, request: PurchaseRequest) -> None:
        prerequisite = request.item.requires
        if prerequisite and request.state.level(prerequisite) <= 0:
            name = self._catalog.get(prerequisite).name
            raise ItemLocked(f"Requires '{name}' first.")


class MaxLevelValidator(PurchaseValidator):
    def check(self, request: PurchaseRequest) -> None:
        max_level = request.item.max_level
        if max_level is not None and request.owned + request.quantity > max_level:
            if request.owned >= max_level:
                raise MaxLevelReached(f"{request.item.name} is already at its maximum level.")
            raise InvalidQuantity(f"Only {max_level - request.owned} more level(s) available.")


class AffordabilityValidator(PurchaseValidator):
    def check(self, request: PurchaseRequest) -> None:
        if not request.state.wallet.can_afford(request.cost):
            raise InsufficientResources(
                "The budget committee laughed at your request. Not enough resources."
            )


def build_purchase_chain(
    catalog: Catalog, *, check_affordability: bool = True
) -> PurchaseValidator:
    head = QuantityValidator()
    tail = head.then(RankValidator()).then(PrerequisiteValidator(catalog)).then(MaxLevelValidator())
    if check_affordability:
        tail.then(AffordabilityValidator())
    return head
