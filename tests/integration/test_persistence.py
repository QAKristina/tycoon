"""Repository/Unit of Work tests against real SQLite: events, modifiers and locking."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.dependencies import build_service
from app.domain.enums import EventStatus
from app.domain.errors import ConcurrencyConflict
from app.game.services import GameService
from app.infrastructure.database import create_db_engine, create_session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from tests.conftest import FakeRandom


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'persist.db'}"


@pytest.fixture
def service(db_url: str) -> GameService:
    svc, _ = build_service(Settings(_env_file=None, database_url=db_url))
    svc.engine.events._rng = FakeRandom(pick="printer_jam")  # deterministic event
    return svc


def _force_event_now(db_url: str, player_id: str) -> None:
    factory = create_session_factory(create_db_engine(db_url))
    with SqlAlchemyUnitOfWork(factory) as uow:
        state = uow.games.get(player_id)
        assert state is not None
        state.next_event_at = 0
        uow.games.save(state)
        uow.commit()


def test_pending_event_and_modifiers_round_trip(service: GameService, db_url: str) -> None:
    player_id = service.create_player("Persistent U").player_id
    _force_event_now(db_url, player_id)

    spawned = service.get_state(player_id)
    assert spawned.pending_event is not None
    assert spawned.pending_event.key == "printer_jam"
    assert [m.target for m in spawned.modifiers] == ["click"]

    reloaded = service.get_state(player_id)
    pending = reloaded.pending_event
    assert pending is not None and pending.id == spawned.pending_event.id
    assert [c.id for c in pending.choices] == ["clear_jam", "technician", "digital"]

    service.resolve_event(player_id, pending.id, "digital", request_id="resolve-0001")
    final = service.get_state(player_id)
    assert final.pending_event is None
    assert final.events[0].status is EventStatus.RESOLVED
    assert final.stats.events_resolved == 1


def test_optimistic_locking_detects_lost_updates(service: GameService, db_url: str) -> None:
    player_id = service.create_player("Locked U").player_id
    factory = create_session_factory(create_db_engine(db_url))
    with SqlAlchemyUnitOfWork(factory) as first, SqlAlchemyUnitOfWork(factory) as second:
        a, b = first.games.get(player_id), second.games.get(player_id)
        assert a is not None and b is not None
        a.wallet.budget = 1
        first.games.save(a)
        first.commit()
        b.wallet.budget = 1_000_000
        with pytest.raises(ConcurrencyConflict):  # stale version: rejected on save or commit
            second.games.save(b)
            second.commit()
    assert service.get_state(player_id).resources.budget < 100
