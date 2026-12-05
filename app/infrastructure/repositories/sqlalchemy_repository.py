"""SQLAlchemy implementation of ``GameRepository`` (Adapter pattern).

The game works with ``GameState`` dataclasses; the database works with rows in
several tables. This class adapts one to the other, so neither side knows about
the other's representation. Swapping SQLite for PostgreSQL only touches the
connection URL; swapping SQLAlchemy for something else only touches this file.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.enums import EventStatus, RankId
from app.domain.errors import ConcurrencyConflict
from app.domain.models import (
    ChoiceOption,
    EventRecord,
    GameState,
    LeaderboardEntry,
    Modifier,
    Stats,
    Wallet,
)
from app.domain.values import Cost
from app.infrastructure.database import (
    AchievementRow,
    EventRow,
    ItemRow,
    ModifierRow,
    PlayerRow,
    ProcessedRequestRow,
)

REQUEST_ID_RETENTION_SECONDS = 3600.0


class SqlAlchemyGameRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------ queries

    def get(self, player_id: str) -> GameState | None:
        row = self._session.get(PlayerRow, player_id)
        return None if row is None else self._to_domain(row)

    def has_processed(self, player_id: str, request_id: str) -> bool:
        return self._session.get(ProcessedRequestRow, (player_id, request_id)) is not None

    def leaderboard(self, limit: int) -> list[LeaderboardEntry]:
        rows = self._session.scalars(
            select(PlayerRow)
            .order_by(PlayerRow.students.desc(), PlayerRow.reputation.desc())
            .limit(limit)
        )
        return [
            LeaderboardEntry(
                university_name=r.university_name,
                rank=RankId(r.rank),
                students=r.students,
                reputation=r.reputation,
                lifetime_budget=float(r.stats.get("lifetime_budget", 0.0)),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------ commands

    def add(self, state: GameState) -> None:
        row = PlayerRow(id=state.player_id)
        self._copy_to_row(state, row)
        self._session.add(row)

    def save(self, state: GameState) -> None:
        row = self._session.get(PlayerRow, state.player_id)
        if row is None or row.version != state.version:
            raise ConcurrencyConflict("The game was updated elsewhere. Please refresh.")
        self._copy_to_row(state, row)

    def mark_processed(self, player_id: str, request_id: str, at: float) -> None:
        self._session.execute(
            delete(ProcessedRequestRow).where(
                ProcessedRequestRow.player_id == player_id,
                ProcessedRequestRow.created_at < at - REQUEST_ID_RETENTION_SECONDS,
            )
        )
        self._session.add(
            ProcessedRequestRow(player_id=player_id, request_id=request_id, created_at=at)
        )

    # ------------------------------------------------------------------ mapping

    @staticmethod
    def _to_domain(row: PlayerRow) -> GameState:
        stats_data: dict[str, Any] = dict(row.stats or {})
        return GameState(
            player_id=row.id,
            university_name=row.university_name,
            wallet=Wallet(row.budget, row.knowledge, row.reputation, row.students),
            created_at=row.created_at,
            last_tick_at=row.last_tick_at,
            next_event_at=row.next_event_at,
            rank=RankId(row.rank),
            items={i.item_id: i.level for i in row.items},
            achievements={a.achievement_id: a.unlocked_at for a in row.achievements},
            modifiers=[
                Modifier(m.source, m.label, m.target, m.factor, m.expires_at) for m in row.modifiers
            ],
            events=[
                EventRecord(
                    id=e.id,
                    key=e.key,
                    title=e.title,
                    description=e.description,
                    icon=e.icon,
                    status=EventStatus(e.status),
                    created_at=e.created_at,
                    expires_at=e.expires_at,
                    choices=[
                        ChoiceOption(c["id"], c["label"], c["description"], Cost(**c["cost"]))
                        for c in e.choices
                    ],
                    chosen=e.chosen,
                    outcome=e.outcome,
                )
                for e in sorted(row.events, key=lambda e: e.created_at)
            ],
            stats=Stats(**stats_data),
            click_tokens=row.click_tokens,
            version=row.version,
            save_version=row.save_version or 1,
        )

    @staticmethod
    def _copy_to_row(state: GameState, row: PlayerRow) -> None:
        row.university_name = state.university_name
        row.save_version = state.save_version
        row.budget = state.wallet.budget
        row.knowledge = state.wallet.knowledge
        row.reputation = state.wallet.reputation
        row.students = state.wallet.students
        row.rank = state.rank.value
        row.created_at = state.created_at
        row.last_tick_at = state.last_tick_at
        row.next_event_at = state.next_event_at
        row.click_tokens = state.click_tokens
        row.stats = asdict(state.stats)

        existing_items = {i.item_id: i for i in row.items}
        new_items = []
        for item_id, level in state.items.items():
            item_row = existing_items.get(item_id) or ItemRow(item_id=item_id)
            item_row.level = level
            new_items.append(item_row)
        row.items = new_items

        existing_achievements = {a.achievement_id: a for a in row.achievements}
        row.achievements = [
            existing_achievements.get(a_id) or AchievementRow(achievement_id=a_id, unlocked_at=at)
            for a_id, at in state.achievements.items()
        ]

        row.modifiers = [
            ModifierRow(
                source=m.source,
                label=m.label,
                target=m.target,
                factor=m.factor,
                expires_at=m.expires_at,
            )
            for m in state.modifiers
        ]

        existing_events = {e.id: e for e in row.events}
        new_events = []
        for record in state.events:
            event_row = existing_events.get(record.id) or EventRow(id=record.id)
            event_row.key = record.key
            event_row.title = record.title
            event_row.description = record.description
            event_row.icon = record.icon
            event_row.status = record.status.value
            event_row.created_at = record.created_at
            event_row.expires_at = record.expires_at
            event_row.choices = [
                {"id": c.id, "label": c.label, "description": c.description, "cost": asdict(c.cost)}
                for c in record.choices
            ]
            event_row.chosen = record.chosen
            event_row.outcome = record.outcome
            new_events.append(event_row)
        row.events = new_events
