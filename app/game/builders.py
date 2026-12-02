"""Builder for new game states.

Used to create the starting university ("1 student, 1 classroom, 1 lecturer")
and, in tests, to set up any scenario in a readable way::

    state = GameStateBuilder("p1", now=0).with_budget(1e6).with_item("library", 3).build()
"""

from __future__ import annotations

from typing import Self

from app.domain.enums import RankId
from app.domain.models import GameState, Stats, Wallet


class GameStateBuilder:
    def __init__(self, player_id: str, now: float) -> None:
        self._player_id = player_id
        self._now = now
        self._name = "University of Donja Gorica (Fan Edition)"
        self._wallet = Wallet()
        self._items: dict[str, int] = {}
        self._rank = RankId.STUDENT_REPRESENTATIVE
        self._achievements: dict[str, float] = {}
        self._first_event_delay = 60.0

    def named(self, name: str) -> Self:
        self._name = name
        return self

    def with_budget(self, amount: float) -> Self:
        self._wallet.budget = amount
        return self

    def with_knowledge(self, amount: float) -> Self:
        self._wallet.knowledge = amount
        return self

    def with_reputation(self, amount: float) -> Self:
        self._wallet.reputation = amount
        return self

    def with_students(self, amount: float) -> Self:
        self._wallet.students = amount
        return self

    def with_item(self, item_id: str, level: int = 1) -> Self:
        self._items[item_id] = level
        return self

    def with_rank(self, rank: RankId) -> Self:
        self._rank = rank
        return self

    def with_achievement(self, achievement_id: str) -> Self:
        self._achievements[achievement_id] = self._now
        return self

    def first_event_after(self, seconds: float) -> Self:
        self._first_event_delay = seconds
        return self

    def build(self) -> GameState:
        return GameState(
            player_id=self._player_id,
            university_name=self._name,
            wallet=Wallet(**{k: getattr(self._wallet, k) for k in Wallet.__slots__}),
            created_at=self._now,
            last_tick_at=self._now,
            next_event_at=self._now + self._first_event_delay,
            rank=self._rank,
            items=dict(self._items),
            achievements=dict(self._achievements),
            stats=Stats(peak_students=self._wallet.students),
        )


def starting_university(player_id: str, name: str, now: float, budget: float) -> GameState:
    """One student, one tiny classroom, one lecturer and an ambitious dream."""
    return (
        GameStateBuilder(player_id, now)
        .named(name)
        .with_budget(budget)
        .with_students(1)
        .with_item("small_classroom", 1)
        .with_item("lecturer", 1)
        .build()
    )
