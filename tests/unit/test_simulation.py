import pytest

from app.domain.models import Modifier
from app.game.balance import Balance
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.production import ProductionCalculator
from app.game.simulation import Simulator, time_slices


@pytest.mark.parametrize(
    ("start", "end", "step", "breakpoints", "expected"),
    [
        (0, 3, 1, [], [(0, 1), (1, 2), (2, 3)]),
        (0, 2.5, 1, [], [(0, 1), (1, 2), (2, 2.5)]),
        (0, 3, 2, [1.5], [(0, 1.5), (1.5, 3)]),
        (0, 3, 10, [-1, 5, 3], [(0, 3)]),
        (5, 5, 1, [], []),
    ],
)
def test_time_slices(
    start: float,
    end: float,
    step: float,
    breakpoints: list[float],
    expected: list[tuple[float, float]],
) -> None:
    assert list(time_slices(start, end, step, breakpoints)) == expected


def test_time_slices_rejects_non_positive_step() -> None:
    with pytest.raises(ValueError, match="positive"):
        list(time_slices(0, 1, 0))


@pytest.fixture
def simulator(catalog: Catalog, balance: Balance) -> Simulator:
    return Simulator(ProductionCalculator(catalog, balance), balance)


def test_advance_accumulates_production(simulator: Simulator, builder: GameStateBuilder) -> None:
    state = builder.with_item("admin_office", 1).build()
    result = simulator.advance(state, 100)
    assert state.wallet.budget == pytest.approx(120)
    assert result.budget == pytest.approx(120)
    assert state.stats.lifetime_budget == pytest.approx(120)
    assert state.last_tick_at == 100


def test_time_going_backwards_changes_nothing(
    simulator: Simulator, builder: GameStateBuilder
) -> None:
    state = builder.with_item("admin_office", 1).build()
    simulator.advance(state, 100)
    result = simulator.advance(state, 50)
    assert result.seconds == 0
    assert state.wallet.budget == pytest.approx(120)


def test_offline_production_is_capped(simulator: Simulator, builder: GameStateBuilder) -> None:
    state = builder.with_item("admin_office", 1).build()
    week = 7 * 24 * 3600
    result = simulator.advance(state, week)
    assert result.capped
    assert result.seconds == Balance().offline_cap_seconds
    assert state.wallet.budget == pytest.approx(1.2 * 8 * 3600)
    assert state.last_tick_at == week


def test_students_grow_up_to_capacity(simulator: Simulator, builder: GameStateBuilder) -> None:
    state = builder.with_students(1).with_item("small_classroom", 1).build()
    simulator.advance(state, 10)
    assert state.wallet.students == pytest.approx(1 + 0.25 * 10)
    simulator.advance(state, 10_000)
    assert state.wallet.students == 8
    assert state.stats.peak_students == 8


def test_modifier_expiring_mid_interval(simulator: Simulator, builder: GameStateBuilder) -> None:
    state = builder.with_item("admin_office", 1).build()
    state.modifiers.append(Modifier("event:1", "Late fees", "budget", 2.0, expires_at=30))
    simulator.advance(state, 100)
    # 30 s doubled + 70 s normal
    assert state.wallet.budget == pytest.approx(1.2 * (30 * 2 + 70))
    assert state.modifiers == []


def test_click_tokens_refill_but_are_capped(
    simulator: Simulator, builder: GameStateBuilder
) -> None:
    state = builder.build()
    simulator.advance(state, 1)
    assert state.click_tokens == pytest.approx(20)
    simulator.advance(state, 100)
    assert state.click_tokens == Balance().click_burst
