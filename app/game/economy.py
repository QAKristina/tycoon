"""Cost strategies (Strategy pattern).

Buildings and staff get more expensive with every copy you own (exponential
growth, like most idle games); research is bought once at a flat price.
Each catalog item is configured with one strategy object.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

from app.domain.models import Wallet
from app.domain.values import Cost


class CostStrategy(Protocol):
    def total_cost(self, base: Cost, owned: int, quantity: int) -> Cost:
        """Price of buying ``quantity`` more when ``owned`` are already owned."""
        ...

    def max_affordable(self, base: Cost, owned: int, wallet: Wallet, cap: int) -> int:
        """How many can be bought right now with the given wallet (at most ``cap``)."""
        ...


@dataclass(frozen=True, slots=True)
class ExponentialCost:
    """price(n) = base * growth^n. Buying q at once is a geometric series."""

    growth: float = 1.15

    def __post_init__(self) -> None:
        if self.growth <= 1:
            raise ValueError("growth must be > 1")

    def total_cost(self, base: Cost, owned: int, quantity: int) -> Cost:
        g = self.growth
        factor = g**owned * (g**quantity - 1) / (g - 1)
        return base * factor

    def max_affordable(self, base: Cost, owned: int, wallet: Wallet, cap: int) -> int:
        limits: list[int] = []
        for price, available in ((base.budget, wallet.budget), (base.knowledge, wallet.knowledge)):
            if price <= 0:
                continue
            # Solve base * g^owned * (g^q - 1)/(g - 1) <= available for q.
            ratio = available * (self.growth - 1) / (price * self.growth**owned) + 1
            limits.append(math.floor(math.log(ratio, self.growth)) if ratio > 1 else 0)
        quantity = min([cap, *limits])
        # Guard against floating point rounding at the boundary.
        while quantity > 0 and not wallet.can_afford(self.total_cost(base, owned, quantity)):
            quantity -= 1
        return max(0, quantity)


@dataclass(frozen=True, slots=True)
class FlatCost:
    """Every copy costs the same (used for one-time research upgrades)."""

    def total_cost(self, base: Cost, owned: int, quantity: int) -> Cost:
        return base * quantity

    def max_affordable(self, base: Cost, owned: int, wallet: Wallet, cap: int) -> int:
        quantity = cap
        while quantity > 0 and not wallet.can_afford(self.total_cost(base, owned, quantity)):
            quantity -= 1
        return quantity


# --------------------------------------------------------------------------- production


class ProductionStrategy(Protocol):
    def output_factor(self, count: int) -> float:
        """How many "units of base production" ``count`` copies are worth."""
        ...

    def next_milestone(self, count: int) -> int | None:
        """Owned amount at which the next bonus kicks in (None if there is none)."""
        ...


@dataclass(frozen=True, slots=True)
class LinearProduction:
    """Every copy/level produces exactly the base amount."""

    def output_factor(self, count: int) -> float:
        return float(count)

    def next_milestone(self, count: int) -> int | None:
        return None


@dataclass(frozen=True, slots=True)
class MilestoneProduction:
    """Linear production that doubles at every milestone (10, 25, 50, ...).

    Rewards the player for "just one more" purchase - a classic idle game hook.
    """

    milestones: tuple[int, ...] = (10, 25, 50, 100, 150, 200, 300, 400)
    factor: float = 2.0

    def output_factor(self, count: int) -> float:
        reached = sum(1 for m in self.milestones if count >= m)
        return count * self.factor**reached

    def next_milestone(self, count: int) -> int | None:
        return next((m for m in self.milestones if m > count), None)
