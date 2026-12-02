"""Shared fixtures: deterministic clock and randomness, a real catalog, an engine."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypeVar

import pytest

from app.game.balance import Balance
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.engine import GameEngine

T = TypeVar("T")


class FakeClock:
    def __init__(self, now: float = 1_000_000.0) -> None:
        self.current = now

    def now(self) -> float:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += seconds


class FakeRandom:
    """Deterministic RandomSource. ``pick`` selects an item by attribute ``key``."""

    def __init__(self, value: float = 0.0, pick: str | None = None) -> None:
        self.value = value
        self.pick = pick

    def random(self) -> float:
        return self.value

    def uniform(self, a: float, b: float) -> float:
        return a

    def weighted_choice(self, items: Sequence[T], weights: Sequence[float]) -> T:
        if self.pick is not None:
            for item in items:
                if getattr(item, "key", None) == self.pick:
                    return item
        return items[0]


@pytest.fixture
def balance() -> Balance:
    return Balance()


@pytest.fixture
def catalog() -> Catalog:
    return Catalog.from_specs(ALL_ITEMS)


@pytest.fixture
def rng() -> FakeRandom:
    return FakeRandom()


@pytest.fixture
def engine(catalog: Catalog, balance: Balance, rng: FakeRandom) -> GameEngine:
    return GameEngine(catalog, balance, rng)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def builder() -> GameStateBuilder:
    # Events far in the future so they do not interfere unless a test wants them.
    return GameStateBuilder("p" * 32, now=0.0).first_event_after(1e9)
