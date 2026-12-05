"""Save migration: count-era saves (save_version 1) load, migrate once and keep playing."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.dependencies import build_service
from app.game.builders import GameStateBuilder
from app.game.migrations import CURRENT_SAVE_VERSION, migrate
from app.infrastructure.database import create_db_engine, init_db


def test_migrate_is_idempotent_and_never_creates_resources() -> None:
    state = GameStateBuilder("m" * 32, now=0).with_item("library", 23).with_budget(500).build()
    state.save_version = 1
    notes = migrate(state, now=3_600)
    assert state.save_version == CURRENT_SAVE_VERSION
    assert state.items == {"library": 23}  # x23 -> Lvl 23, 1:1
    assert state.last_tick_at == 3_600  # the hour offline is not paid out under new rules
    assert state.wallet.budget == 500
    assert len(notes) == 1
    assert migrate(state, now=7_200) == []  # second run: nothing happens
    assert state.last_tick_at == 3_600


def test_old_database_gets_the_column_and_old_saves_migrate_on_load(tmp_path: Path) -> None:
    db = tmp_path / "old.db"
    url = f"sqlite:///{db}"
    service, engine = build_service(Settings(_env_file=None, database_url=url))
    player = service.create_player("Old Save U").player_id
    engine.dispose()

    # Make it look like a save from before the level system: no save_version column,
    # an hour since the last visit, a few levels owned.
    with sqlite3.connect(db) as con:
        con.execute("ALTER TABLE players DROP COLUMN save_version")
        con.execute("UPDATE players SET last_tick_at = last_tick_at - 3600, budget = 42")
        con.execute(
            "UPDATE player_items SET level = 23 WHERE player_id = ? AND item_id = ?",
            (player, "small_classroom"),
        )

    init_db(create_db_engine(url))  # adds the column with default 1
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT save_version FROM players").fetchone() == (1,)

    service, _ = build_service(Settings(_env_file=None, database_url=url))
    snapshot = service.get_state(player)
    assert snapshot.notifications[0].title == "Your university was upgraded"
    classroom = next(i for i in snapshot.items if i.id == "small_classroom")
    assert classroom.level == 23
    assert snapshot.resources.budget == pytest.approx(42, abs=1)  # no hour of free income
    # It keeps playing, and the migration does not run again.
    assert not any(
        n.title.startswith("Your university") for n in service.get_state(player).notifications
    )
    service.click(player, 5)
