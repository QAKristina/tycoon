"""Application service: loads a game, runs one engine action, saves it.

This is the only place that knows about transactions, request idempotency and
per-player locking. The API routes call it and contain no game logic.
"""

from __future__ import annotations

import copy
import threading
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, TypeVar

from app.domain.errors import DuplicateRequest, GameError, PlayerNotFound
from app.domain.interfaces import Clock, UnitOfWork
from app.domain.models import GameState, LeaderboardEntry, PlayerSettings
from app.game.builders import demo_university
from app.game.commands import Quantity
from app.game.context import Notification
from app.game.engine import ActionOutcome, GameEngine
from app.game.migrations import migrate
from app.game.snapshot import GameSnapshot

Action = Callable[[GameState, float], ActionOutcome | list[Notification]]
T = TypeVar("T")
MAX_DEMO_SPEED = 100.0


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
        self, player_id: str, item_id: str, quantity: Quantity, request_id: str | None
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

    # ------------------------------------------------------------------ demo mode

    def create_demo(self) -> GameSnapshot:
        """A prepared mid-game university, flagged as a demo (only demos may speed up)."""
        now = self._clock.now()
        state = demo_university(self._id_factory(), now)
        state.click_tokens = self._engine.balance.click_burst
        with self._uow_factory() as uow:
            uow.games.add(state)
            uow.sessions.save_settings(PlayerSettings(state.player_id, is_demo=True))
            uow.commit()
        hello = Notification(
            "rank",
            "Demo campus loaded",
            "A busy Dean-level university. Try the AI Rector and the HPC Lab!",
            "🎬",
        )
        return self._engine.snapshot(state, now, [hello])

    def set_speed(self, player_id: str, speed: float) -> PlayerSettings:
        def change(settings: PlayerSettings) -> None:
            settings.speed = speed

        return self.update_settings(player_id, change)

    def force_event(self, player_id: str) -> ActionResponse:
        if not self.settings(player_id).is_demo:
            raise GameError("Events can only be triggered on demo universities.")
        return self._execute(
            player_id, None, lambda s, now: self._engine.force_event(s, now).notifications
        )

    def apply_action(
        self, player_id: str, action_id: str, request_id: str | None = None
    ) -> ActionResponse:
        """Run an agent action id (``build:library``, ``event:ignore``...) - used by the AI."""
        return self._execute(
            player_id, request_id, lambda s, now: self._engine.apply(s, action_id, now)
        )

    def observe(self, player_id: str, read: Callable[[GameState, float], T]) -> T:
        """Sync the game to now, save it, and call ``read`` on a private *copy*.

        The AI planner runs its rollouts on that copy outside the player lock, so it
        can never corrupt the real state or block the player's requests.
        """
        captured: list[tuple[GameState, float]] = []

        def action(state: GameState, now: float) -> list[Notification]:
            notes = self._engine.sync(state, now).notifications
            captured.append((copy.deepcopy(state), now))
            return notes

        self._execute(player_id, None, action)
        state, now = captured[0]
        return read(state, now)

    # ------------------------------------------------------------------ settings

    def settings(self, player_id: str) -> PlayerSettings:
        with self._uow_factory() as uow:
            if uow.games.get(player_id) is None:
                raise PlayerNotFound("This university does not exist (yet).")
            return uow.sessions.get_settings(player_id)

    def update_settings(
        self, player_id: str, change: Callable[[PlayerSettings], None]
    ) -> PlayerSettings:
        """Change settings atomically (the demo clock is folded in first)."""
        with self._player_lock(player_id), self._uow_factory() as uow:
            if uow.games.get(player_id) is None:
                raise PlayerNotFound("This university does not exist (yet).")
            settings = uow.sessions.get_settings(player_id)
            settings.fold_speed(self._clock.now())
            change(settings)
            if not settings.is_demo and settings.speed != 1.0:
                raise GameError("Only demo universities can speed up time.")
            if settings.speed != 0.0:  # 0 = paused (demo only)
                settings.speed = max(1.0, min(MAX_DEMO_SPEED, settings.speed))
            uow.sessions.save_settings(settings)
            uow.commit()
            return settings

    def ai_players(self) -> list[str]:
        with self._uow_factory() as uow:
            return uow.sessions.ai_players()

    def game_time(self, player_id: str) -> float:
        with self._uow_factory() as uow:
            return uow.sessions.get_settings(player_id).game_time(self._clock.now())

    def leaderboard(self, limit: int = 10) -> list[LeaderboardEntry]:
        with self._uow_factory() as uow:
            return uow.games.leaderboard(limit)

    # ------------------------------------------------------------------ plumbing

    def _game_now(self, uow: UnitOfWork, player_id: str, *, paused: bool = False) -> float:
        """Game time of this university. Equal to real time unless a demo is sped up."""
        settings = uow.sessions.get_settings(player_id)
        real = self._clock.now()
        if settings.speed != 1.0:
            settings.fold_speed(real, paused=paused)
            uow.sessions.save_settings(settings)
        return settings.game_time(real)

    def _execute(self, player_id: str, request_id: str | None, action: Action) -> ActionResponse:
        with self._player_lock(player_id), self._uow_factory() as uow:
            state = uow.games.get(player_id)
            if state is None:
                raise PlayerNotFound("This university does not exist (yet).")
            if request_id and uow.games.has_processed(player_id, request_id):
                raise DuplicateRequest("This request was already processed.")
            now = self._game_now(uow, player_id, paused=state.pending_event is not None)
            migrated = migrate(state, now)  # old saves: count era -> level system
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
            sped_up = uow.sessions.get_settings(player_id).speed != 1.0
            uow.commit()

        notes = outcome.notifications if isinstance(outcome, ActionOutcome) else outcome
        if sped_up:  # a 100x demo is not "away for hours": skip the welcome-back toast
            notes[:] = [n for n in notes if n.kind != "offline"]
        notes[:0] = migrated

        if isinstance(outcome, ActionOutcome):
            snapshot = self._engine.snapshot(state, now, outcome.notifications)
            return ActionResponse(snapshot, outcome.result.message, outcome.result.data)
        return ActionResponse(self._engine.snapshot(state, now, outcome))
