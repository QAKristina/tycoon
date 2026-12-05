"""Convenience constructor for a fully wired, seeded engine (no web, no database).

Used by the AI planner (rollouts), the HPC batch simulator and tests::

    engine = create_engine(seed=42)
    state = engine.new_game("a" * 32, "Headless U", now=0.0)
    engine.apply(state, "build:coffee_machine", now=0.0)
    engine.advance(state, 60)
"""

from __future__ import annotations

from dataclasses import replace

from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.engine import GameEngine
from app.game.rng import SeededRandom

_CATALOG: Catalog | None = None


def default_catalog() -> Catalog:
    """The catalog is immutable, so one instance is shared per process."""
    global _CATALOG  # noqa: PLW0603 - a tiny process-local cache of immutable data
    if _CATALOG is None:
        _CATALOG = Catalog.from_specs(ALL_ITEMS)
    return _CATALOG


def headless_balance(step_seconds: float = 15.0, base: Balance | None = None) -> Balance:
    """A coarser simulation step for batch runs (results differ only by rounding)."""
    return replace(base or Balance(), tick_seconds=step_seconds)


def create_engine(
    seed: int | None = None, balance: Balance | None = None, catalog: Catalog | None = None
) -> GameEngine:
    return GameEngine(catalog or default_catalog(), balance or Balance(), SeededRandom(seed))
