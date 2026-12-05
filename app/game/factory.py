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
from app.game.engine import GameEngine
from app.game.profiles import DEFAULT_PROFILE, get_profile
from app.game.rng import SeededRandom


def default_catalog() -> Catalog:
    """The default profile's catalogue (immutable, cached per process)."""
    return get_profile(DEFAULT_PROFILE).catalog


def headless_balance(step_seconds: float = 15.0, base: Balance | None = None) -> Balance:
    """A coarser simulation step for batch runs (results differ only by rounding)."""
    return replace(base or Balance(), tick_seconds=step_seconds)


def create_engine(
    seed: int | None = None,
    balance: Balance | None = None,
    catalog: Catalog | None = None,
    profile: str = DEFAULT_PROFILE,
) -> GameEngine:
    chosen = get_profile(profile)
    return GameEngine(catalog or chosen.catalog, balance or chosen.balance, SeededRandom(seed))
