"""Characterization tests: they pin the economy as it was before the level rework.

They are marked ``balance_v1`` and run against the ``balance_v1`` profile, which must
keep reproducing these numbers. ``balance_v2`` is allowed to differ.
"""

from __future__ import annotations

import pytest

from app.domain.enums import RankId
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.production import ProductionCalculator
from app.game.profiles import get_profile
from app.game.progression import rank_state

pytestmark = pytest.mark.balance_v1


@pytest.fixture(scope="module")
def v1() -> tuple[Catalog, ProductionCalculator]:
    profile = get_profile("balance_v1")
    return profile.catalog, ProductionCalculator(profile.catalog, profile.balance)


@pytest.mark.parametrize(
    ("item", "level", "quantity", "budget", "knowledge"),
    [
        ("small_classroom", 0, 1, 15.0, 0),
        ("small_classroom", 0, 10, 304.56, 0),
        ("small_classroom", 10, 1, 60.68, 0),
        ("small_classroom", 10, 10, 1232.10, 0),
        ("library", 24, 1, 25762.66, 0),
        ("lecturer", 5, 1, 221.25, 0),
        ("coffee_machine", 3, 1, 164.78, 0),
        ("fist", 2, 1, 96000.0, 9600.0),
    ],
)
def test_costs(
    v1: tuple[Catalog, ProductionCalculator],
    item: str,
    level: int,
    quantity: int,
    budget: float,
    knowledge: float,
) -> None:
    cost = v1[0].get(item).cost_for(level, quantity)
    assert cost.budget == pytest.approx(budget, abs=0.01)
    assert cost.knowledge == pytest.approx(knowledge, abs=0.01)


@pytest.mark.parametrize(
    ("item", "level", "budget", "knowledge", "reputation"),
    [
        ("small_classroom", 9, 0, 2.7, 0),
        ("small_classroom", 10, 0, 6.0, 0),  # x2 milestone at level 10
        ("library", 25, 0, 400.0, 5.0),  # two milestones (10, 25)
        ("admin_office", 50, 480.0, 0, 0),
    ],
)
def test_production(
    v1: tuple[Catalog, ProductionCalculator],
    item: str,
    level: int,
    budget: float,
    knowledge: float,
    reputation: float,
) -> None:
    state = GameStateBuilder("p" * 32, 0).with_item(item, level).build()
    rates = v1[1].report(state, 0).by_source[item]
    assert (rates.budget, rates.knowledge, rates.reputation) == pytest.approx(
        (budget, knowledge, reputation)
    )


@pytest.mark.parametrize(
    ("rank", "students", "reputation"),
    [
        (RankId.DEPARTMENT_COORDINATOR, 25, 3),
        (RankId.DEAN, 200, 60),
        (RankId.VICE_RECTOR, 1_500, 5_000),
        (RankId.RECTOR, 8_000, 200_000),
        (RankId.UNIVERSITY_EMPEROR, 40_000, 5_000_000),
    ],
)
def test_rank_thresholds(rank: RankId, students: int, reputation: int) -> None:
    requirement = rank_state(rank).requirement
    assert (requirement.students, requirement.reputation) == (students, reputation)


def test_unlock_conditions(v1: tuple[Catalog, ProductionCalculator]) -> None:
    catalog = v1[0]
    assert catalog.get("lecture_hall").required_rank is RankId.DEAN
    assert catalog.get("mega_dome").required_rank is RankId.RECTOR
    assert catalog.get("triplicate_forms").requires == "rubber_stamp"


def test_no_upkeep_and_neutral_happiness_in_v1(v1: tuple[Catalog, ProductionCalculator]) -> None:
    state = GameStateBuilder("p" * 32, 0).with_item("lecturer", 20).build()
    report = v1[1].report(state, 0)
    assert report.upkeep == 0
    assert report.happiness == 1.0


# --------------------------------------------------------------------------- balance_v2 rules


def test_v2_staff_upkeep_grows_with_level_and_reduces_net_budget() -> None:
    profile = get_profile("balance_v2")
    calc = ProductionCalculator(profile.catalog, profile.balance)
    low = calc.report(GameStateBuilder("p" * 32, 0).with_item("secretary", 5).build(), 0)
    high = calc.report(GameStateBuilder("p" * 32, 0).with_item("secretary", 10).build(), 0)
    assert low.upkeep == pytest.approx(5 * 0.06)
    assert high.upkeep == pytest.approx(2 * low.upkeep)
    assert high.total.budget == pytest.approx(
        high.by_source["secretary"].budget + high.by_source["students"].budget - high.upkeep
    )


def test_v2_happiness_from_coffee_and_crises() -> None:
    from app.domain.models import Modifier  # noqa: PLC0415

    profile = get_profile("balance_v2")
    calc = ProductionCalculator(profile.catalog, profile.balance)
    state = GameStateBuilder("p" * 32, 0).with_item("coffee_machine", 10).build()
    assert calc.report(state, 0).happiness == pytest.approx(1.2)
    state.modifiers.append(Modifier("event:x", "Crisis", "knowledge", 0.5, 100))
    assert calc.report(state, 0).happiness == pytest.approx(1.2 * 0.9)
