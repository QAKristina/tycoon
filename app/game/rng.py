"""Seeded randomness for the game (pure standard library, no I/O).

All randomness in the engine goes through a ``RandomSource``; this is the real
one. Same seed + same commands = same game, which the AI planner and the HPC
batch simulator rely on.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


class SeededRandom:
    """Game randomness (not used for anything security related)."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)

    def random(self) -> float:
        return self._rng.random()

    def uniform(self, a: float, b: float) -> float:
        return self._rng.uniform(a, b)

    def weighted_choice(self, items: Sequence[T], weights: Sequence[float]) -> T:
        return self._rng.choices(list(items), weights=list(weights), k=1)[0]
