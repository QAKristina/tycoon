"""Persistence of player settings and AI decisions (Repository / Adapter).

Kept apart from ``SqlAlchemyGameRepository`` because none of this is game state:
the engine never sees it.
"""

from __future__ import annotations

from dataclasses import asdict, fields

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.enums import AiMode, DecisionStatus
from app.domain.models import DecisionRecord, PlayerSettings
from app.infrastructure.database import DecisionRow, PlayerSettingsRow

DECISION_RETENTION = 200  # per player


class SqlAlchemySessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------ settings

    def get_settings(self, player_id: str) -> PlayerSettings:
        row = self._session.get(PlayerSettingsRow, player_id)
        if row is None:
            return PlayerSettings(player_id)
        return PlayerSettings(
            player_id=row.player_id,
            ai_mode=AiMode(row.ai_mode),
            speed=row.speed,
            time_offset=row.time_offset,
            last_real=row.last_real,
            is_demo=row.is_demo,
        )

    def save_settings(self, settings: PlayerSettings) -> None:
        values = asdict(settings)
        values["ai_mode"] = settings.ai_mode.value
        row = self._session.get(PlayerSettingsRow, settings.player_id)
        if row is None:
            self._session.add(PlayerSettingsRow(**values))
        else:
            for key, value in values.items():
                setattr(row, key, value)

    def ai_players(self) -> list[str]:
        """Universities whose AI Rector is switched on."""
        return list(
            self._session.scalars(
                select(PlayerSettingsRow.player_id).where(PlayerSettingsRow.ai_mode != "off")
            )
        )

    # ------------------------------------------------------------------ decisions

    def add_decision(self, record: DecisionRecord) -> None:
        values = asdict(record)
        values["mode"] = record.mode.value
        values["status"] = record.status.value
        self._session.add(DecisionRow(**values))
        self._session.flush()
        old = select(DecisionRow.id).where(DecisionRow.player_id == record.player_id)
        stale = list(
            self._session.scalars(
                old.order_by(DecisionRow.created_at.desc()).offset(DECISION_RETENTION)
            )
        )
        if stale:
            self._session.execute(delete(DecisionRow).where(DecisionRow.id.in_(stale)))

    def get_decision(self, player_id: str, decision_id: str) -> DecisionRecord | None:
        row = self._session.get(DecisionRow, decision_id)
        if row is None or row.player_id != player_id:
            return None
        return _to_record(row)

    def update_decision(self, record: DecisionRecord) -> None:
        row = self._session.get(DecisionRow, record.id)
        if row is not None:
            row.status = record.status.value
            row.result = record.result

    def recent_decisions(self, player_id: str, limit: int) -> list[DecisionRecord]:
        rows = self._session.scalars(
            select(DecisionRow)
            .where(DecisionRow.player_id == player_id)
            .order_by(DecisionRow.created_at.desc())
            .limit(limit)
        )
        return [_to_record(r) for r in rows]


def _to_record(row: DecisionRow) -> DecisionRecord:
    values = {f.name: getattr(row, f.name) for f in fields(DecisionRecord)}
    values["mode"] = AiMode(row.mode)
    values["status"] = DecisionStatus(row.status)
    return DecisionRecord(**values)


class InMemorySessionRepository:
    """Test double with the same interface."""

    def __init__(self) -> None:
        self.settings: dict[str, PlayerSettings] = {}
        self.decisions: dict[str, DecisionRecord] = {}

    def get_settings(self, player_id: str) -> PlayerSettings:
        stored = self.settings.get(player_id)
        return PlayerSettings(**asdict(stored)) if stored else PlayerSettings(player_id)

    def save_settings(self, settings: PlayerSettings) -> None:
        self.settings[settings.player_id] = PlayerSettings(**asdict(settings))

    def ai_players(self) -> list[str]:
        return [p for p, s in self.settings.items() if s.ai_mode is not AiMode.OFF]

    def add_decision(self, record: DecisionRecord) -> None:
        self.decisions[record.id] = DecisionRecord(**asdict(record))

    def get_decision(self, player_id: str, decision_id: str) -> DecisionRecord | None:
        record = self.decisions.get(decision_id)
        if record is None or record.player_id != player_id:
            return None
        return DecisionRecord(**asdict(record))

    def update_decision(self, record: DecisionRecord) -> None:
        if record.id in self.decisions:
            self.decisions[record.id] = DecisionRecord(**asdict(record))

    def recent_decisions(self, player_id: str, limit: int) -> list[DecisionRecord]:
        mine = [d for d in self.decisions.values() if d.player_id == player_id]
        mine.sort(key=lambda d: d.created_at, reverse=True)
        return [DecisionRecord(**asdict(d)) for d in mine[:limit]]
