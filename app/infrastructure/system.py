"""Real implementations of the Clock and RandomSource protocols."""

from __future__ import annotations

import time

from app.game.rng import SeededRandom

# The random source is pure, so it lives in the game layer; the old name is kept.
PythonRandom = SeededRandom


class SystemClock:
    def now(self) -> float:
        return time.time()
