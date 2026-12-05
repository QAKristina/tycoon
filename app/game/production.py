"""Passive production: how much the university earns per second.

* Permanent bonuses (faculties, research, coffee machines, rank, achievements)
  are collected into a ``BonusTable``.
* Each producer (an owned building/staff type, the student body, recruitment)
  is a ``ProductionSource``.
* Temporary effects from random events are applied with the **Decorator**
  pattern: ``BoostedSource`` wraps any source and changes its output without the
  source knowing about it. Stacking two events = wrapping twice.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from app.domain.models import GameState, Modifier
from app.domain.values import RATE_COMPONENTS, Rates
from app.game.balance import Balance
from app.game.catalog import BonusSpec, Catalog, CatalogItem
from app.game.progression import rank_state

PRODUCED_RESOURCES = ("budget", "knowledge", "reputation")


class BonusTable:
    """Aggregated permanent multipliers: ``(1 + sum of add) * product of mul``."""

    def __init__(self) -> None:
        self._add: defaultdict[str, float] = defaultdict(float)
        self._mul: defaultdict[str, float] = defaultdict(lambda: 1.0)

    def add(self, target: str, amount: float) -> None:
        self._add[target] += amount

    def mul(self, target: str, factor: float) -> None:
        self._mul[target] *= factor

    def apply(self, bonus: BonusSpec, level: int, scale: float = 1.0) -> None:
        if bonus.mode == "add":
            self.add(bonus.target, bonus.amount * level * scale)
        else:
            self.mul(bonus.target, bonus.amount**level)

    def get(self, target: str) -> float:
        return (1.0 + self._add.get(target, 0.0)) * self._mul.get(target, 1.0)

    def additive(self, target: str) -> float:
        return self._add.get(target, 0.0)


# --------------------------------------------------------------------------- sources


class ProductionSource(ABC):
    key: str
    tags: frozenset[str]

    @abstractmethod
    def rates(self) -> Rates:
        """Output per second (before global resource multipliers)."""


class ItemSource(ProductionSource):
    """All copies of one owned item, e.g. "7 x Small Classroom"."""

    def __init__(self, item: CatalogItem, count: int, bonuses: BonusTable) -> None:
        self.key = item.id
        self.tags = item.tags
        self._item = item
        self._count = count
        self._bonuses = bonuses

    def rates(self) -> Rates:
        factor = self._item.production_strategy.output_factor(self._count)
        factor *= self._bonuses.get(f"item:{self._item.id}")
        factor *= math.prod(self._bonuses.get(f"tag:{tag}") for tag in self.tags)
        return self._item.production.scaled(factor)


class StudentSource(ProductionSource):
    """Students pay tuition and (sometimes) study."""

    key = "students"
    tags = frozenset({"students"})

    def __init__(self, students: float, balance: Balance) -> None:
        self._students = students
        self._balance = balance

    def rates(self) -> Rates:
        return Rates(
            budget=self._students * self._balance.tuition_per_student,
            knowledge=self._students * self._balance.knowledge_per_student,
        )


class RecruitmentSource(ProductionSource):
    """Reputation attracts new students."""

    key = "recruitment"
    tags = frozenset({"recruitment"})

    def __init__(self, reputation: float, balance: Balance) -> None:
        self._reputation = reputation
        self._balance = balance

    def rates(self) -> Rates:
        b = self._balance
        return Rates(attraction=b.base_attraction + self._reputation * b.attraction_per_reputation)


class BoostedSource(ProductionSource):
    """Decorator: applies one temporary modifier to the wrapped source."""

    def __init__(self, inner: ProductionSource, modifier: Modifier) -> None:
        self._inner = inner
        self._modifier = modifier
        self.key = inner.key
        self.tags = inner.tags

    def rates(self) -> Rates:
        base = self._inner.rates()
        target, factor = self._modifier.target, self._modifier.factor
        if target.startswith("tag:"):
            return base.scaled(factor) if target[4:] in self.tags else base
        if target == "all":
            for component in PRODUCED_RESOURCES:
                base = base.scale_component(component, factor)
            return base
        if target in RATE_COMPONENTS:
            return base.scale_component(target, factor)
        return base  # e.g. "click" modifiers do not affect passive production


def decorate(source: ProductionSource, modifiers: Iterable[Modifier]) -> ProductionSource:
    for modifier in modifiers:
        source = BoostedSource(source, modifier)
    return source


# --------------------------------------------------------------------------- calculator


@dataclass(slots=True)
class ProductionReport:
    total: Rates
    by_source: dict[str, Rates] = field(default_factory=dict)
    capacity: float = 0.0
    click_value: float = 0.0
    upkeep: float = 0.0  # €/s of staff upkeep, already subtracted from ``total.budget``
    happiness: float = 1.0  # multiplier on KP and student attraction (balance_v2)


class ProductionCalculator:
    def __init__(self, catalog: Catalog, balance: Balance) -> None:
        self._catalog = catalog
        self._balance = balance

    @property
    def balance(self) -> Balance:
        return self._balance

    def owned(self, state: GameState) -> Iterator[tuple[CatalogItem, int]]:
        for item_id, level in state.items.items():
            if level > 0 and item_id in self._catalog:
                yield self._catalog.get(item_id), level

    def bonus_table(self, state: GameState) -> BonusTable:
        table = BonusTable()
        owned = list(self.owned(state))
        # Pass 1: bonuses that boost specific items (e.g. "Double Espresso").
        for item, level in owned:
            for bonus in item.bonuses:
                if bonus.target.startswith("item:"):
                    table.apply(bonus, level)
        # Pass 2: everything else; an item's own bonuses scale with its item multiplier.
        for item, level in owned:
            scale = table.get(f"item:{item.id}")
            for bonus in item.bonuses:
                if not bonus.target.startswith("item:"):
                    table.apply(bonus, level, scale)
        rank = rank_state(state.rank)
        table.add("all", rank.production_bonus)
        table.add("all", self._balance.achievement_bonus * len(state.achievements))
        table.mul("click", rank.click_multiplier)
        return table

    def sources(
        self,
        state: GameState,
        table: BonusTable,
        owned: list[tuple[CatalogItem, int]] | None = None,
    ) -> list[ProductionSource]:
        sources: list[ProductionSource] = [
            ItemSource(item, level, table)
            for item, level in (owned if owned is not None else self.owned(state))
            if not item.production.is_zero
        ]
        sources.append(StudentSource(state.wallet.students, self._balance))
        sources.append(RecruitmentSource(state.wallet.reputation, self._balance))
        return sources

    def report(
        self, state: GameState, now: float, table: BonusTable | None = None
    ) -> ProductionReport:
        """Production per second. ``table`` may be passed in when the caller knows the
        permanent bonuses cannot have changed (the simulator reuses it for every slice)."""
        table = table or self.bonus_table(state)
        owned = list(self.owned(state))
        modifiers = state.active_modifiers(now)
        global_factor = {res: table.get(res) * table.get("all") for res in PRODUCED_RESOURCES} | {
            "attraction": table.get("attraction")
        }

        happiness = self.happiness(table, modifiers)
        global_factor["knowledge"] *= happiness
        global_factor["attraction"] *= happiness

        total = Rates()
        by_source: dict[str, Rates] = {}
        for source in self.sources(state, table, owned):
            raw = decorate(source, modifiers).rates()
            final = Rates(**{c: getattr(raw, c) * global_factor[c] for c in RATE_COMPONENTS})
            by_source[source.key] = final
            total = total + final

        capacity = sum(item.capacity * level for item, level in owned)
        capacity *= table.get("capacity")
        upkeep = sum(item.upkeep * level for item, level in owned)
        click_value = self._click_value(owned, table, modifiers, total)
        if upkeep:
            total = total + Rates(budget=-upkeep)
        return ProductionReport(
            total=total,
            by_source=by_source,
            capacity=capacity,
            click_value=click_value,
            upkeep=upkeep,
            happiness=happiness,
        )

    def happiness(self, table: BonusTable, modifiers: list[Modifier]) -> float:
        """1.0 in balance_v1. In v2: coffee (+) and active crises (-), clamped."""
        b = self._balance
        if not b.happiness_enabled:
            return 1.0
        crises = sum(1 for m in modifiers if m.factor < 1)
        value = table.get("happiness") * (1 + b.happiness_per_crisis * crises)
        return max(b.happiness_min, min(b.happiness_max, value))

    def rates(self, state: GameState, now: float) -> Rates:
        return self.report(state, now).total

    def _click_value(
        self,
        owned: list[tuple[CatalogItem, int]],
        table: BonusTable,
        modifiers: list[Modifier],
        total: Rates,
    ) -> float:
        flat = self._balance.base_click + sum(
            item.click_power * level * table.get(f"item:{item.id}")
            for item, level in owned
            if item.click_power
        )
        value = flat * table.get("click")
        for modifier in modifiers:
            if modifier.target in ("click", "all"):
                value *= modifier.factor
        return value + table.additive("click_income") * total.budget
