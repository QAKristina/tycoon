"""Abstractions (Protocols) that the game depends on.

The game layer only talks to these interfaces; concrete implementations are
injected at start-up (Dependency Inversion). Tests inject fakes.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar

from app.domain.models import GameState, LeaderboardEntry

T = TypeVar("T")


class Clock(Protocol):
    """Source of the current time in seconds (UNIX epoch)."""

    def now(self) -> float: ...


class RandomSource(Protocol):
    """Source of randomness, so events are deterministic in tests."""

    def random(self) -> float: ...

    def uniform(self, a: float, b: float) -> float: ...

    def weighted_choice(self, items: Sequence[T], weights: Sequence[float]) -> T: ...


class GameRepository(Protocol):
    """Persistence port for game states (implemented by an Adapter over SQLAlchemy)."""

    def get(self, player_id: str) -> GameState | None: ...

    def add(self, state: GameState) -> None: ...

    def save(self, state: GameState) -> None: ...

    def has_processed(self, player_id: str, request_id: str) -> bool: ...

    def mark_processed(self, player_id: str, request_id: str, at: float) -> None: ...

    def leaderboard(self, limit: int) -> list[LeaderboardEntry]: ...


class UnitOfWork(Protocol):
    """A transaction boundary. Used as a context manager."""

    @property
    def games(self) -> GameRepository: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(self, *exc_info: object) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
