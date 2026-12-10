"""Application service for the AI Rector: modes, diary, advisor suggestions, turns.

Like ``GameService`` it only orchestrates: the engine owns the rules, the
``AIRector`` owns the thinking. Actions chosen by the AI are executed through
``GameService.apply_action`` - the same path, validation and idempotency as a
human request (the decision id is used as the request id).
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.ai.providers import PROMPT_VERSION
from app.ai.rector import AIRector, DecisionCadence, RectorMemory, RectorTurn
from app.domain.enums import AiMode, DecisionStatus
from app.domain.errors import GameError
from app.domain.interfaces import Clock, UnitOfWork
from app.domain.models import DecisionRecord, GameState, PlayerSettings
from app.game.actions import PURCHASE_KINDS
from app.game.services import ActionResponse, GameService

log = logging.getLogger("tycoon.ai")

DIARY_LENGTH = 25
MIN_REAL_GAP = 2.0  # seconds of real time between two decisions (TYCOON_AI_MIN_GAP)


class DecisionNotFound(GameError):
    status_code = 404


@dataclass(frozen=True, slots=True)
class RectorStatus:
    mode: AiMode
    provider: str
    model: str
    online: bool
    offline_reason: str | None
    thinking: bool
    diary: list[DecisionRecord] = field(default_factory=list)
    suggestion: DecisionRecord | None = None


class RectorService:
    def __init__(
        self,
        games: GameService,
        uow_factory: Callable[[], UnitOfWork],
        rector: AIRector,
        cadence: DecisionCadence,
        clock: Clock,
        id_factory: Callable[[], str] = lambda: uuid.uuid4().hex,
        min_real_gap: float = MIN_REAL_GAP,
    ) -> None:
        self._games = games
        self._min_real_gap = min_real_gap
        self._uow_factory = uow_factory
        self.rector = rector
        self._cadence = cadence
        self._clock = clock
        self._id_factory = id_factory
        self._memory: dict[str, RectorMemory] = {}
        self._urgent: set[str] = set()
        self._thinking: set[str] = set()
        self._last_real: dict[str, float] = {}
        self._last_turn: dict[str, dict[str, Any]] = {}  # "How it decided": one per player
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ queries

    def status(self, player_id: str) -> RectorStatus:
        settings = self._games.settings(player_id)  # raises PlayerNotFound
        with self._uow_factory() as uow:
            diary = uow.sessions.recent_decisions(player_id, DIARY_LENGTH)
        suggestion = next((d for d in diary if d.status is DecisionStatus.SUGGESTED), None)
        brain = self.rector.brain
        return RectorStatus(
            mode=settings.ai_mode,
            provider=brain.name,
            model=brain.model,
            online=brain.online or brain.primary is None,
            offline_reason=None if brain.online else brain.last_error,
            thinking=player_id in self._thinking,
            diary=diary,
            suggestion=suggestion,
        )

    # ------------------------------------------------------------------ commands

    def set_mode(self, player_id: str, mode: AiMode) -> RectorStatus:
        def change(settings: PlayerSettings) -> None:
            settings.ai_mode = mode

        self._games.update_settings(player_id, change)
        if mode is AiMode.OFF:
            self._dismiss_open(player_id, "The human took the wheel again.")
        else:
            self.request_decision(player_id)
        return self.status(player_id)

    def request_decision(self, player_id: str) -> None:
        """Ask for a decision on the next runner tick (e.g. the "Start AI Rector" button)."""
        with self._lock:
            self._urgent.add(player_id)

    def accept(self, player_id: str, decision_id: str) -> ActionResponse:
        record = self._open_suggestion(player_id, decision_id)
        try:
            response = self._games.apply_action(player_id, record.action_id, record.id)
        except GameError as exc:
            record.status, record.result = DecisionStatus.FAILED, exc.message
            self._update(record)
            raise
        record.status, record.result = DecisionStatus.ACCEPTED, response.message
        self._update(record)
        return response

    def dismiss(self, player_id: str, decision_id: str) -> None:
        record = self._open_suggestion(player_id, decision_id)
        record.status, record.result = DecisionStatus.DISMISSED, "The human said no. Fair."
        self._update(record)

    # ------------------------------------------------------------------ the loop

    def due_players(self) -> list[str]:
        """Universities with the AI switched on that are not already thinking."""
        with self._lock:
            busy = set(self._thinking)
        return [p for p in self._games.ai_players() if p not in busy]

    def run_turn(self, player_id: str) -> DecisionRecord | None:
        """Observe -> (maybe) think -> act. Returns the decision, or None if not due."""
        with self._lock:
            if player_id in self._thinking:
                return None
            self._thinking.add(player_id)
            urgent = player_id in self._urgent
            self._urgent.discard(player_id)
        try:
            return self._turn(player_id, urgent)
        finally:
            with self._lock:
                self._thinking.discard(player_id)

    def _turn(self, player_id: str, urgent: bool) -> DecisionRecord | None:
        mode = self._games.settings(player_id).ai_mode
        if mode is AiMode.OFF:
            return None
        state, now = self._games.observe(player_id, lambda s, n: (s, n))
        reason = (
            "requested" if urgent else self._cadence.reason(self._memory.get(player_id), state, now)
        )
        if reason is None:
            return None
        real = self._clock.now()
        too_soon = real - self._last_real.get(player_id, -1e9) < self._min_real_gap
        if too_soon and reason != "requested":
            # At 100x the cadence (and crises) would fire several times per second. A crisis
            # can wait: while it is pending the demo runs at 1x, so the answer is never late.
            return None
        self._last_real[player_id] = real
        turn = self.rector.think(state, now)
        self._memory[player_id] = self._cadence.remember(state, now, turn)
        record = self._record(player_id, state, now, mode, turn)
        log.info(
            "rector %s… %s -> %s via %s (%s, %.0f ms)%s",
            player_id[:6], reason, record.action_id, record.provider, record.model,
            record.latency_ms, f" fallback: {record.fallback_reason}" if record.fallback_reason
            else "",
        )  # fmt: skip

        if mode is AiMode.ADVISOR:
            self._dismiss_open(player_id, "Superseded by a fresher idea.")
            record.status = DecisionStatus.SUGGESTED
        elif (scored := turn.observation.scored(record.action_id)) and not scored.action.valid:
            # A "save up" option: buy nothing now, the cadence re-plans when it is affordable.
            record.status = DecisionStatus.SAVING
            record.result = "Saving up for it."
        else:
            try:
                response = self._games.apply_action(player_id, record.action_id, record.id)
                record.status, record.result = DecisionStatus.APPLIED, response.message
            except GameError as exc:
                record.status, record.result = DecisionStatus.FAILED, exc.message
        with self._uow_factory() as uow:
            uow.sessions.add_decision(record)
            uow.commit()
        self._last_turn[player_id] = {
            "decision_id": record.id,
            "reason": reason,
            "observation": turn.observation.payload,
            "action_id": record.action_id,
            "reasoning": record.reasoning,
            "expected_effect": record.expected_effect,
            "provider": record.provider,
            "model": record.model,
            "latency_ms": record.latency_ms,
            "fallback_reason": record.fallback_reason,
            "status": record.status.value,
        }
        return record

    def last_turn(self, player_id: str) -> dict[str, Any] | None:
        """What the Rector saw and answered last time (kept in memory, not persisted)."""
        self._games.settings(player_id)  # raises PlayerNotFound
        return self._last_turn.get(player_id)

    # ------------------------------------------------------------------ helpers

    def _record(
        self, player_id: str, state: GameState, now: float, mode: AiMode, turn: RectorTurn
    ) -> DecisionRecord:
        guarded = turn.guarded
        decision = guarded.decision
        scored = turn.observation.scored(decision.action_id)
        action = scored.action if scored else None
        return DecisionRecord(
            id=self._id_factory(),
            player_id=player_id,
            game_time=now,
            created_at=self._clock.now(),
            mode=mode,
            provider=guarded.provider,
            model=guarded.model,
            prompt_version=PROMPT_VERSION,
            observation_hash=turn.observation.digest,
            action_id=decision.action_id,
            action_label=action.label if action else decision.action_id,
            target=action.target if action and action.kind in PURCHASE_KINDS else None,
            reasoning=decision.reasoning,
            expected_effect=decision.expected_effect,
            latency_ms=turn.think_ms,
            status=DecisionStatus.SUGGESTED,
            day=turn.observation.day,
            fallback_reason=guarded.fallback_reason,
        )

    def _open_suggestion(self, player_id: str, decision_id: str) -> DecisionRecord:
        with self._uow_factory() as uow:
            record = uow.sessions.get_decision(player_id, decision_id)
        if record is None or record.status is not DecisionStatus.SUGGESTED:
            raise DecisionNotFound("This suggestion is no longer on the table.")
        return record

    def _dismiss_open(self, player_id: str, why: str) -> None:
        with self._uow_factory() as uow:
            for record in uow.sessions.recent_decisions(player_id, DIARY_LENGTH):
                if record.status is DecisionStatus.SUGGESTED:
                    record.status, record.result = DecisionStatus.DISMISSED, why
                    uow.sessions.update_decision(record)
            uow.commit()

    def _update(self, record: DecisionRecord) -> None:
        with self._uow_factory() as uow:
            uow.sessions.update_decision(record)
            uow.commit()
