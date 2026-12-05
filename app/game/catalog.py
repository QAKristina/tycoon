"""Everything the player can buy: buildings, staff, faculties and research.

Patterns used here:

* **Inheritance + Template Method** - ``CatalogItem`` holds the shared data and
  algorithm (``cost_for``); subclasses only declare their category and sensible
  defaults (staff get cheaper growth, faculties have 5 levels, research is bought once).
* **Factory** - ``ItemFactory`` turns plain data (see ``catalog_data.py``) into the
  right ``CatalogItem`` subclass. Subclasses register themselves with a decorator.
* **Composite** - research upgrades form a tree of branches (``ResearchBranch``)
  and upgrades (``ResearchLeaf``) that expose the same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal, TypeVar

from app.domain.enums import Category, RankId
from app.domain.errors import UnknownItem
from app.domain.values import Cost, Rates
from app.game.economy import (
    CostStrategy,
    ExponentialCost,
    FlatCost,
    LinearProduction,
    MilestoneProduction,
    ProductionStrategy,
)

BonusMode = Literal["add", "mul"]
ItemT = TypeVar("ItemT", bound="CatalogItem")


@dataclass(frozen=True, slots=True)
class BonusSpec:
    """A permanent bonus granted per level of an item.

    ``add`` bonuses with the same target are summed (+5% and +10% = +15%);
    ``mul`` bonuses multiply (x2 then x2 = x4). Targets are resources
    ("budget", "knowledge", "reputation"), "all", "click", "attraction",
    "capacity", "click_income", ``tag:<tag>`` or ``item:<item id>``.
    """

    target: str
    amount: float
    mode: BonusMode = "add"

    def describe(self) -> str:
        label = _TARGET_LABELS.get(self.target)
        if label is None:
            label = self.target.split(":", 1)[-1].replace("_", " ")
            label = f"{label.title()} output"
        if self.target == "click_income":
            return f"Clicks also earn {self.amount:.0%} of your €/s"
        if self.mode == "mul":
            return f"{label} x{self.amount:g}"
        return f"{label} +{self.amount:.0%}"


_TARGET_LABELS = {
    "budget": "Budget production",
    "knowledge": "Knowledge production",
    "reputation": "Reputation gain",
    "all": "All production",
    "click": "Click power",
    "attraction": "Student attraction",
    "tag:lab": "Computer lab output",
    "tag:staff": "Staff output",
    "tag:ai": "AI output",
    "happiness": "Happiness",
}


@dataclass(frozen=True, kw_only=True)
class CatalogItem(ABC):
    """Base class of every purchasable thing."""

    id: str
    name: str
    description: str
    icon: str
    base_cost: Cost
    production: Rates = field(default_factory=Rates)
    capacity: float = 0.0  # student seats provided per level
    click_power: float = 0.0  # flat € added to each click per level
    upkeep: float = 0.0  # €/s paid per level (staff salaries in balance_v2)
    bonuses: tuple[BonusSpec, ...] = ()
    tags: frozenset[str] = frozenset()
    required_rank: RankId = RankId.STUDENT_REPRESENTATIVE
    requires: str | None = None  # id of an item that must be owned first
    max_level: int | None = None
    cost_strategy: CostStrategy = field(default=ExponentialCost(1.15))
    production_strategy: ProductionStrategy = field(default=MilestoneProduction())

    @property
    @abstractmethod
    def category(self) -> Category:
        """The shop tab this item belongs to."""

    # Template method: the algorithm is fixed, the strategy objects vary.
    def cost_for(self, owned: int, quantity: int = 1) -> Cost:
        return self.cost_strategy.total_cost(self.base_cost, owned, quantity)

    def effect_lines(self) -> list[str]:
        """Human readable list of effects for tooltips."""
        lines: list[str] = []
        p = self.production
        if p.budget:
            lines.append(f"+€{p.budget:g}/s")
        if p.knowledge:
            lines.append(f"+{p.knowledge:g} KP/s")
        if p.reputation:
            lines.append(f"+{p.reputation:g} reputation/s")
        if p.attraction:
            lines.append(f"+{p.attraction:g} students/s attraction")
        if self.capacity:
            lines.append(f"+{self.capacity:g} student seats")
        if self.click_power:
            lines.append(f"+€{self.click_power:g} per click")
        lines.extend(b.describe() for b in self.bonuses)
        if self.upkeep:
            lines.append(f"Upkeep €{self.upkeep:g}/s per level")
        return lines


class ItemFactory:
    """Creates catalog items from plain dictionaries (Factory pattern)."""

    _registry: ClassVar[dict[Category, type[CatalogItem]]] = {}

    @classmethod
    def register(cls, category: Category) -> Callable[[type[ItemT]], type[ItemT]]:
        """Class decorator: ``@ItemFactory.register(Category.BUILDING)``."""

        def decorator(item_cls: type[ItemT]) -> type[ItemT]:
            cls._registry[category] = item_cls
            return item_cls

        return decorator

    @classmethod
    def create(cls, spec: Mapping[str, Any]) -> CatalogItem:
        data = dict(spec)
        category = Category(data.pop("category"))
        item_cls = cls._registry[category]
        data["base_cost"] = Cost(**data.pop("cost"))
        if "production" in data:
            data["production"] = Rates(**data["production"])
        data["bonuses"] = tuple(BonusSpec(*b) for b in data.get("bonuses", ()))
        data["tags"] = frozenset(data.get("tags", ()))
        if "required_rank" in data:
            data["required_rank"] = RankId(data["required_rank"])
        return item_cls(**data)


@ItemFactory.register(Category.BUILDING)
@dataclass(frozen=True, kw_only=True)
class Building(CatalogItem):
    @property
    def category(self) -> Category:
        return Category.BUILDING


@ItemFactory.register(Category.STAFF)
@dataclass(frozen=True, kw_only=True)
class StaffMember(CatalogItem):
    cost_strategy: CostStrategy = field(default=ExponentialCost(1.15))

    def __post_init__(self) -> None:
        # Every staff member is affected by "staff" bonuses (and by staff disasters).
        object.__setattr__(self, "tags", self.tags | {"staff"})

    @property
    def category(self) -> Category:
        return Category.STAFF


@ItemFactory.register(Category.FACULTY)
@dataclass(frozen=True, kw_only=True)
class Faculty(CatalogItem):
    max_level: int | None = 5
    cost_strategy: CostStrategy = field(default=ExponentialCost(4.0))
    production_strategy: ProductionStrategy = field(default=LinearProduction())

    @property
    def category(self) -> Category:
        return Category.FACULTY


@ItemFactory.register(Category.RESEARCH)
@dataclass(frozen=True, kw_only=True)
class ResearchUpgrade(CatalogItem):
    branch: str
    max_level: int | None = 1
    cost_strategy: CostStrategy = field(default=FlatCost())
    production_strategy: ProductionStrategy = field(default=LinearProduction())

    @property
    def category(self) -> Category:
        return Category.RESEARCH


# --------------------------------------------------------------------------- composite


class ResearchNode(ABC):
    """Common interface of research branches and individual upgrades (Composite)."""

    @abstractmethod
    def __iter__(self) -> Iterator[ResearchUpgrade]:
        """Iterate over every upgrade below this node."""

    def completed(self, items: Mapping[str, int]) -> int:
        return sum(1 for upgrade in self if items.get(upgrade.id, 0) > 0)

    def total(self) -> int:
        return sum(1 for _ in self)


class ResearchLeaf(ResearchNode):
    def __init__(self, upgrade: ResearchUpgrade) -> None:
        self.upgrade = upgrade

    def __iter__(self) -> Iterator[ResearchUpgrade]:
        yield self.upgrade


class ResearchBranch(ResearchNode):
    def __init__(self, name: str, children: Iterable[ResearchNode] = ()) -> None:
        self.name = name
        self.children: list[ResearchNode] = list(children)

    def add(self, node: ResearchNode) -> None:
        self.children.append(node)

    def __iter__(self) -> Iterator[ResearchUpgrade]:
        for child in self.children:
            yield from child


# --------------------------------------------------------------------------- catalog


class Catalog:
    """Read-only collection of every item definition, in display order."""

    def __init__(self, items: Iterable[CatalogItem]) -> None:
        self._items: dict[str, CatalogItem] = {}
        for item in items:
            if item.id in self._items:
                raise ValueError(f"Duplicate item id: {item.id}")
            self._items[item.id] = item
        for item in self._items.values():
            if item.requires and item.requires not in self._items:
                raise ValueError(f"{item.id} requires unknown item {item.requires}")

    @classmethod
    def from_specs(cls, specs: Iterable[Mapping[str, Any]]) -> Catalog:
        return cls(ItemFactory.create(spec) for spec in specs)

    def __iter__(self) -> Iterator[CatalogItem]:
        return iter(self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, item_id: object) -> bool:
        return item_id in self._items

    def get(self, item_id: str) -> CatalogItem:
        try:
            return self._items[item_id]
        except KeyError:
            raise UnknownItem(
                f"There is no such thing as '{item_id}' at this university."
            ) from None

    def by_category(self, category: Category) -> Iterator[CatalogItem]:
        return (item for item in self if item.category is category)

    def research_tree(self) -> ResearchBranch:
        root = ResearchBranch("All research")
        branches: dict[str, ResearchBranch] = {}
        for item in self.by_category(Category.RESEARCH):
            if not isinstance(item, ResearchUpgrade):
                continue
            if item.branch not in branches:
                branches[item.branch] = ResearchBranch(item.branch)
                root.add(branches[item.branch])
            branches[item.branch].add(ResearchLeaf(item))
        return root
