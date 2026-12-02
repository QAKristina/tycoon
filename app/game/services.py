"""Application service: loads a game, runs one engine action, saves it.

This is the only place that knows about transactions, request idempotency and
per-player locking. The API routes call it and contain no game logic.
"""

from __future__ import annotations

import threading
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

from app.domain.errors import DuplicateRequest, GameError, PlayerNotFound
from app.domain.interfaces import Clock, UnitOfWork
from app.domain.models import GameState, LeaderboardEntry
from app.game.context import Notification
from app.game.engine import ActionOutcome, GameEngine
from app.game.snapshot import GameSnapshot

Action = Callable[[GameState, float], ActionOutcome | list[Notification]]


@dataclass(frozen=True, slots=True)
class ActionResponse:
    state: GameSnapshot
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


class GameService:
    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        engine: GameEngine,
        clock: Clock,
        id_factory: Callable[[], str] = lambda: uuid.uuid4().hex,
    ) -> None:
        self._uow_factory = uow_factory
        self._engine = engine
        self._clock = clock
        self._id_factory = id_factory
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._locks_guard = threading.Lock()

    @contextmanager
    def _player_lock(self, player_id: str) -> Iterator[None]:
        """Serialise requests of the same player inside this process."""
        with self._locks_guard:
            lock = self._locks[player_id]
        with lock:
            yield

    @property
    def engine(self) -> GameEngine:
        return self._engine

    # ------------------------------------------------------------------ use cases

    def create_player(self, university_name: str) -> GameSnapshot:
        now = self._clock.now()
        state = self._engine.new_game(self._id_factory(), university_name, now)
        with self._uow_factory() as uow:
            uow.games.add(state)
            uow.commit()
        welcome = Notification(
            "info",
            "Welcome, Student Representative!",
            "You have 1 student, 1 tiny classroom, 1 lecturer and a dream. "
            "Start approving documents!",
            "🎓",
        )
        return self._engine.snapshot(state, now, [welcome])

    def get_state(self, player_id: str) -> GameSnapshot:
        return self._execute(
            player_id, None, lambda s, now: self._engine.sync(s, now).notifications
        ).state

    def click(self, player_id: str, count: int) -> ActionResponse:
        return self._execute(player_id, None, lambda s, now: self._engine.click(s, count, now))

    def purchase(
        self, player_id: str, item_id: str, quantity: int | Literal["max"], request_id: str | None
    ) -> ActionResponse:
        return self._execute(
            player_id, request_id, lambda s, now: self._engine.purchase(s, item_id, quantity, now)
        )

    def resolve_event(
        self, player_id: str, event_id: str, choice_id: str, request_id: str | None
    ) -> ActionResponse:
        return self._execute(
            player_id,
            request_id,
            lambda s, now: self._engine.resolve_event(s, event_id, choice_id, now),
        )

    def leaderboard(self, limit: int = 10) -> list[LeaderboardEntry]:
        with self._uow_factory() as uow:
            return uow.games.leaderboard(limit)

    # ------------------------------------------------------------------ plumbing

    def _execute(self, player_id: str, request_id: str | None, action: Action) -> ActionResponse:
        with self._player_lock(player_id), self._uow_factory() as uow:
            state = uow.games.get(player_id)
            if state is None:
                raise PlayerNotFound("This university does not exist (yet).")
            if request_id and uow.games.has_processed(player_id, request_id):
                raise DuplicateRequest("This request was already processed.")
            now = self._clock.now()
            try:
                outcome = action(state, now)
            except GameError:
                # The action was rejected, but time still passed: keep the synced state
                # so that failed requests cannot be used to re-roll random events.
                uow.games.save(state)
                uow.commit()
                raise
            uow.games.save(state)
            if request_id:
                uow.games.mark_processed(player_id, request_id, now)
            uow.commit()

        if isinstance(outcome, ActionOutcome):
            snapshot = self._engine.snapshot(state, now, outcome.notifications)
            return ActionResponse(snapshot, outcome.result.message, outcome.result.data)
        return ActionResponse(self._engine.snapshot(state, now, outcome))
