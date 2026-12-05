"""Application service tests with an in-memory Unit of Work and a fake clock."""

from unittest.mock import Mock

import pytest

from app.domain.errors import (
    ConcurrencyConflict,
    DuplicateRequest,
    InsufficientResources,
    PlayerNotFound,
)
from app.game.engine import GameEngine
from app.game.services import GameService
from app.infrastructure.repositories.memory_repository import InMemoryGameRepository
from app.infrastructure.repositories.session_repository import InMemorySessionRepository
from app.infrastructure.unit_of_work import InMemoryUnitOfWork
from tests.conftest import FakeClock

PLAYER = "c" * 32


@pytest.fixture
def repo() -> InMemoryGameRepository:
    return InMemoryGameRepository()


@pytest.fixture
def service(engine: GameEngine, clock: FakeClock, repo: InMemoryGameRepository) -> GameService:
    return GameService(lambda: InMemoryUnitOfWork(repo), engine, clock, id_factory=lambda: PLAYER)


def test_create_and_load_player(service: GameService, clock: FakeClock) -> None:
    snapshot = service.create_player("Test University")
    assert snapshot.player_id == PLAYER
    assert snapshot.notifications[0].title.startswith("Welcome")
    clock.advance(10)
    state = service.get_state(PLAYER)
    # classroom + lecturer = 1.3 KP/s, plus 0.04 KP/s per student while students grow
    # from 1 by 0.25/s (integrated in 1-second slices: sum of 1 + 0.25t for t = 0..9).
    # The "First Student" achievement (+1% production) unlocks halfway, hence rel=1%.
    expected = 1.3 * 10 + 0.04 * sum(1 + 0.25 * t for t in range(10))
    assert state.resources.knowledge == pytest.approx(expected, rel=0.01)
    assert state.resources.students == pytest.approx(3.5, rel=0.02)  # + a bit from reputation


def test_unknown_player(service: GameService) -> None:
    with pytest.raises(PlayerNotFound):
        service.get_state("d" * 32)


def test_duplicate_request_ids_are_rejected(service: GameService) -> None:
    service.create_player("Test University")
    service.click(PLAYER, 10)
    service.purchase(PLAYER, "small_classroom", 1, request_id="req-00001")
    with pytest.raises(DuplicateRequest):
        service.purchase(PLAYER, "small_classroom", 1, request_id="req-00001")
    assert service.get_state(PLAYER).items[0].level == 2


def test_failed_action_still_saves_elapsed_time(
    service: GameService, clock: FakeClock, repo: InMemoryGameRepository
) -> None:
    service.create_player("Test University")
    clock.advance(5)
    with pytest.raises(InsufficientResources):
        service.purchase(PLAYER, "library", 1, request_id="req-00002")
    stored = repo.get(PLAYER)
    assert stored is not None
    assert stored.last_tick_at == clock.now()
    # a failed request id is not burned: the player may retry it once they can afford it
    assert not repo.has_processed(PLAYER, "req-00002")


def test_click_response_contains_server_result(service: GameService) -> None:
    service.create_player("Test University")
    response = service.click(PLAYER, 5)
    assert response.data["accepted"] == 5
    assert response.state.resources.budget == pytest.approx(15)


def test_leaderboard(service: GameService) -> None:
    service.create_player("Test University")
    board = service.leaderboard()
    assert [e.university_name for e in board] == ["Test University"]


def test_stale_save_raises_conflict(repo: InMemoryGameRepository, engine: GameEngine) -> None:
    state = engine.new_game(PLAYER, "U", now=0)
    repo.add(state)
    first, second = repo.get(PLAYER), repo.get(PLAYER)
    assert first is not None and second is not None
    repo.save(first)
    with pytest.raises(ConcurrencyConflict):
        repo.save(second)


def test_service_uses_injected_clock(engine: GameEngine, repo: InMemoryGameRepository) -> None:
    clock = Mock()
    clock.now.return_value = 123.0
    service = GameService(
        lambda: InMemoryUnitOfWork(repo), engine, clock, id_factory=lambda: PLAYER
    )
    snapshot = service.create_player("Mocked U")
    assert snapshot.server_time == 123.0
    clock.now.assert_called()


def test_demo_speed_runs_game_time_faster(engine: GameEngine, clock: FakeClock) -> None:
    repo, sessions = InMemoryGameRepository(), InMemorySessionRepository()
    svc = GameService(lambda: InMemoryUnitOfWork(repo, sessions), engine, clock, lambda: PLAYER)
    svc.create_demo()
    svc.set_speed(PLAYER, 10)
    start = svc.game_time(PLAYER)
    clock.advance(6)
    svc.get_state(PLAYER)  # folds 6 real seconds at 10x
    assert svc.game_time(PLAYER) - start == pytest.approx(60)
    svc.set_speed(PLAYER, 1)
    clock.advance(5)
    assert svc.game_time(PLAYER) - start == pytest.approx(65)


def test_a_pending_crisis_pauses_the_demo_speed_up() -> None:
    from app.domain.models import PlayerSettings  # noqa: PLC0415

    settings = PlayerSettings("p" * 32, speed=100, is_demo=True, last_real=1_000.0)
    settings.fold_speed(1_001.0, paused=True)
    assert settings.time_offset == 0  # paused: one real second = one game second
    settings.fold_speed(1_002.0)
    assert settings.time_offset == pytest.approx(99)
