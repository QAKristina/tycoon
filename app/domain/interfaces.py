"""Abstractions (Protocols) that the game depends on.

The game layer only talks to these interfaces; concrete implementations are
injected at start-up (Dependency Inversion). Tests inject fakes.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar

from app.domain.models import DecisionRecord, GameState, LeaderboardEntry, PlayerSettings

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


class SessionRepository(Protocol):
    """Persistence port for non-game data: AI mode, demo clock, AI decisions."""

    def get_settings(self, player_id: str) -> PlayerSettings: ...

    def save_settings(self, settings: PlayerSettings) -> None: ...

    def ai_players(self) -> list[str]: ...

    def add_decision(self, record: DecisionRecord) -> None: ...

    def get_decision(self, player_id: str, decision_id: str) -> DecisionRecord | None: ...

    def update_decision(self, record: DecisionRecord) -> None: ...

    def recent_decisions(self, player_id: str, limit: int) -> list[DecisionRecord]: ...


class UnitOfWork(Protocol):
    """A transaction boundary. Used as a context manager."""

    @property
    def games(self) -> GameRepository: ...

    @property
    def sessions(self) -> SessionRepository: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(self, *exc_info: object) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
