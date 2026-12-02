import pytest

from app.domain.enums import RankId
from app.domain.models import Modifier
from app.domain.values import Rates
from app.game.balance import Balance
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.production import (
    BonusTable,
    BoostedSource,
    ItemSource,
    ProductionCalculator,
    StudentSource,
)


@pytest.fixture
def calc(catalog: Catalog, balance: Balance) -> ProductionCalculator:
    return ProductionCalculator(catalog, balance)


def test_starting_university_rates(calc: ProductionCalculator, builder: GameStateBuilder) -> None:
    state = builder.with_students(1).with_item("small_classroom").with_item("lecturer").build()
    report = calc.report(state, 0)
    # classroom 0.3 + lecturer 1.0 + 1 student * 0.04
    assert report.total.knowledge == pytest.approx(1.34)
    assert report.total.budget == pytest.approx(0.08)
    assert report.total.attraction == pytest.approx(0.25)
    assert report.capacity == 8
    assert report.click_value == 1


def test_bonus_table_add_and_mul() -> None:
    table = BonusTable()
    table.add("budget", 0.1)
    table.add("budget", 0.2)
    table.mul("budget", 2)
    assert table.get("budget") == pytest.approx(2.6)
    assert table.get("nothing") == 1
    assert table.additive("budget") == pytest.approx(0.3)


def test_coffee_machines_boost_everything_and_espresso_doubles_them(
    calc: ProductionCalculator, builder: GameStateBuilder
) -> None:
    base = builder.with_item("admin_office", 1)
    plain = calc.rates(base.build(), 0).budget
    with_coffee = calc.rates(base.with_item("coffee_machine", 10).build(), 0).budget
    with_espresso = calc.rates(base.with_item("double_espresso", 1).build(), 0).budget
    assert with_coffee == pytest.approx(plain * 1.2)
    assert with_espresso == pytest.approx(plain * 1.4)


def test_milestones_and_item_multipliers(
    calc: ProductionCalculator, builder: GameStateBuilder
) -> None:
    state = builder.with_item("admin_office", 10).with_item("triplicate_forms").build()
    # 10 offices * 1.2 €/s, doubled by the 10-milestone, doubled by research
    assert calc.report(state, 0).by_source["admin_office"].budget == pytest.approx(48)


def test_rank_and_achievements_add_global_bonus(
    calc: ProductionCalculator, builder: GameStateBuilder
) -> None:
    state = (
        builder.with_item("admin_office", 1)
        .with_rank(RankId.DEAN)
        .with_achievement("first_student")
        .with_achievement("paper_pusher")
        .build()
    )
    assert calc.rates(state, 0).budget == pytest.approx(1.2 * (1 + 0.10 + 0.02))
    assert calc.report(state, 0).click_value == pytest.approx(2.0)


def test_click_value_with_secretaries_stamp_and_income_share(
    calc: ProductionCalculator, builder: GameStateBuilder
) -> None:
    state = (
        builder.with_item("secretary", 2)
        .with_item("rubber_stamp")
        .with_item("digital_signature")
        .build()
    )
    report = calc.report(state, 0)
    expected = (1 + 2) * 2 + 0.05 * report.total.budget
    assert report.click_value == pytest.approx(expected)


def test_temporary_modifiers_decorate_sources(
    calc: ProductionCalculator, builder: GameStateBuilder
) -> None:
    state = builder.with_item("computer_lab", 1).with_item("library", 1).build()
    normal = calc.report(state, 0)
    state.modifiers.append(Modifier("event:x", "No internet", "tag:lab", 0.0, expires_at=100))
    broken = calc.report(state, 50)
    assert broken.by_source["computer_lab"].knowledge == 0
    assert broken.by_source["library"] == normal.by_source["library"]
    # expired modifiers are ignored
    assert calc.report(state, 150).by_source["computer_lab"] == normal.by_source["computer_lab"]


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("knowledge", Rates(budget=1, knowledge=4, reputation=1)),
        ("all", Rates(budget=2, knowledge=4, reputation=2)),
        ("tag:students", Rates(budget=2, knowledge=4, reputation=2)),
        ("tag:other", Rates(budget=1, knowledge=2, reputation=1)),
        ("click", Rates(budget=1, knowledge=2, reputation=1)),
    ],
)
def test_boosted_source_targets(target: str, expected: Rates) -> None:
    class Fixed(StudentSource):
        def rates(self) -> Rates:
            return Rates(budget=1, knowledge=2, reputation=1)

    source = Fixed(0, Balance())
    boosted = BoostedSource(source, Modifier("s", "l", target, 2.0, 10))
    assert boosted.rates() == expected
    assert boosted.tags == source.tags


def test_item_source_applies_tag_bonuses(catalog: Catalog) -> None:
    table = BonusTable()
    table.add("tag:lab", 0.5)
    source = ItemSource(catalog.get("computer_lab"), 1, table)
    assert source.rates().knowledge == pytest.approx(22 * 1.5)
