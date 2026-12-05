"""SQLAlchemy engine/session setup and the ORM tables."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Engine,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    sessionmaker,
)


class Base(DeclarativeBase):
    pass


class PlayerRow(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    university_name: Mapped[str] = mapped_column(String(80))
    budget: Mapped[float] = mapped_column(Float, default=0.0)
    knowledge: Mapped[float] = mapped_column(Float, default=0.0)
    reputation: Mapped[float] = mapped_column(Float, default=0.0)
    students: Mapped[float] = mapped_column(Float, default=0.0)
    rank: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[float] = mapped_column(Float)
    last_tick_at: Mapped[float] = mapped_column(Float)
    next_event_at: Mapped[float] = mapped_column(Float)
    click_tokens: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # Save format: 1 = "count" era, 2 = level system. Added later, see ``init_db``.
    save_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    items: Mapped[list[ItemRow]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    achievements: Mapped[list[AchievementRow]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    modifiers: Mapped[list[ModifierRow]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list[EventRow]] = relationship(cascade="all, delete-orphan", lazy="selectin")

    # Optimistic locking: UPDATE ... WHERE version = <loaded version>.
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


class ItemRow(Base):
    __tablename__ = "player_items"

    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    level: Mapped[int] = mapped_column(Integer)


class AchievementRow(Base):
    __tablename__ = "player_achievements"

    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    achievement_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    unlocked_at: Mapped[float] = mapped_column(Float)


class ModifierRow(Base):
    __tablename__ = "active_modifiers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(120))
    target: Mapped[str] = mapped_column(String(64))
    factor: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float] = mapped_column(Float)


class EventRow(Base):
    __tablename__ = "event_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    choices: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    chosen: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProcessedRequestRow(Base):
    """Request ids already handled - protects against double-submitted purchases."""

    __tablename__ = "processed_requests"

    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    request_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[float] = mapped_column(Float, index=True)


class PlayerSettingsRow(Base):
    """AI mode and demo clock per university. A separate table, so older databases
    get it from ``create_all`` without a migration and old saves keep working."""

    __tablename__ = "player_settings"

    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    ai_mode: Mapped[str] = mapped_column(String(16), default="off", index=True)
    speed: Mapped[float] = mapped_column(Float, default=1.0)
    time_offset: Mapped[float] = mapped_column(Float, default=0.0)
    last_real: Mapped[float] = mapped_column(Float, default=0.0)
    is_demo: Mapped[bool] = mapped_column(default=False)


class DecisionRow(Base):
    """The AI Rector's decisions (Rector's Diary + audit log for the HPC comparison)."""

    __tablename__ = "ai_decisions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), index=True)
    game_time: Mapped[float] = mapped_column(Float)
    created_at: Mapped[float] = mapped_column(Float, index=True)
    mode: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(16))
    observation_hash: Mapped[str] = mapped_column(String(64))
    action_id: Mapped[str] = mapped_column(String(80))
    action_label: Mapped[str] = mapped_column(String(160))
    target: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reasoning: Mapped[str] = mapped_column(Text)
    expected_effect: Mapped[str] = mapped_column(Text)
    latency_ms: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    day: Mapped[int] = mapped_column(Integer, default=1)
    fallback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)


def _ensure_sqlite_directory(url: str) -> None:
    prefix = "sqlite:///"
    if url.startswith(prefix) and ":memory:" not in url:
        Path(url.removeprefix(prefix)).parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(url: str) -> Engine:
    _ensure_sqlite_directory(url)
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 15}
    engine = create_engine(url, connect_args=connect_args)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)


def _add_missing_columns(engine: Engine) -> None:
    """Tiny schema migration for databases created before a column existed.

    ``create_all`` creates missing *tables* but never alters existing ones. Old saves
    get ``save_version = 1`` and are upgraded by ``app/game/migrations.py`` on load.
    """
    columns = {c["name"] for c in inspect(engine).get_columns("players")}
    if "save_version" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE players ADD COLUMN save_version INTEGER NOT NULL DEFAULT 1")
            )


def create_session_factory(engine: Engine) -> sessionmaker[Any]:
    return sessionmaker(bind=engine, expire_on_commit=False)
