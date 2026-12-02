"""In-memory ``GameRepository`` - handy for unit tests and experiments."""

from __future__ import annotations

import copy

from app.domain.errors import ConcurrencyConflict
from app.domain.models import GameState, LeaderboardEntry


class InMemoryGameRepository:
    def __init__(self) -> None:
        self._states: dict[str, GameState] = {}
        self._processed: set[tuple[str, str]] = set()

    def get(self, player_id: str) -> GameState | None:
        state = self._states.get(player_id)
        return copy.deepcopy(state) if state else None

    def add(self, state: GameState) -> None:
        self._states[state.player_id] = copy.deepcopy(state)

    def save(self, state: GameState) -> None:
        stored = self._states.get(state.player_id)
        if stored is None or stored.version != state.version:
            raise ConcurrencyConflict("The game was updated elsewhere. Please refresh.")
        saved = copy.deepcopy(state)
        saved.version += 1
        self._states[state.player_id] = saved

    def has_processed(self, player_id: str, request_id: str) -> bool:
        return (player_id, request_id) in self._processed

    def mark_processed(self, player_id: str, request_id: str, at: float) -> None:
        self._processed.add((player_id, request_id))

    def leaderboard(self, limit: int) -> list[LeaderboardEntry]:
        ordered = sorted(self._states.values(), key=lambda s: s.wallet.students, reverse=True)
        return [
            LeaderboardEntry(
                s.university_name,
                s.rank,
                s.wallet.students,
                s.wallet.reputation,
                s.stats.lifetime_budget,
            )
            for s in ordered[:limit]
        ]
