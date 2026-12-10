import pytest

from app.domain.enums import Category, RankId
from app.domain.errors import UnknownItem
from app.game.catalog import (
    BonusSpec,
    Building,
    Catalog,
    Faculty,
    ItemFactory,
    ResearchUpgrade,
    StaffMember,
)
from app.game.catalog_data import ALL_ITEMS


@pytest.mark.parametrize(
    ("category", "cls"),
    [
        ("building", Building),
        ("staff", StaffMember),
        ("faculty", Faculty),
    ],
)
def test_factory_creates_the_right_subclass(category: str, cls: type) -> None:
    item = ItemFactory.create(
        {
            "id": "x",
            "name": "X",
            "icon": "x",
            "description": "d",
            "cost": {"budget": 1},
            "category": category,
        }
    )
    assert isinstance(item, cls)
    assert item.category is Category(category)


def test_factory_parses_research_bonuses_and_ranks() -> None:
    item = ItemFactory.create(
        {
            "id": "r",
            "name": "R",
            "icon": "r",
            "description": "d",
            "cost": {"budget": 1},
            "category": "research",
            "branch": "B",
            "bonuses": [("click", 2, "mul")],
            "required_rank": "dean",
        }
    )
    assert isinstance(item, ResearchUpgrade)
    assert item.max_level == 1
    assert item.bonuses == (BonusSpec("click", 2, "mul"),)
    assert item.required_rank is RankId.DEAN


def test_staff_members_are_tagged_as_staff(catalog: Catalog) -> None:
    assert all("staff" in s.tags for s in catalog.by_category(Category.STAFF))
    assert "staff" not in catalog.get("library").tags


def test_real_catalog_is_consistent(catalog: Catalog) -> None:
    assert len(catalog) == len(ALL_ITEMS)
    assert all(f.max_level == 5 for f in catalog.by_category(Category.FACULTY))
    with pytest.raises(UnknownItem):
        catalog.get("time_machine")


def test_catalog_rejects_duplicates_and_unknown_prerequisites() -> None:
    spec = {
        "id": "a",
        "name": "A",
        "icon": "a",
        "description": "d",
        "cost": {"budget": 1},
        "category": "building",
    }
    with pytest.raises(ValueError, match="Duplicate"):
        Catalog.from_specs([spec, spec])
    with pytest.raises(ValueError, match="requires unknown"):
        Catalog.from_specs([{**spec, "requires": "ghost"}])


def test_research_tree_is_a_composite(catalog: Catalog) -> None:
    tree = catalog.research_tree()
    research = list(catalog.by_category(Category.RESEARCH))
    assert tree.total() == len(research)
    assert {u.id for u in tree} == {r.id for r in research}
    assert tree.completed({"rubber_stamp": 1, "double_espresso": 1}) == 2
    bureaucracy = next(b for b in tree.children if getattr(b, "name", "") == "Administration")
    assert bureaucracy.completed({"rubber_stamp": 1}) == 1


def test_effect_lines_describe_items(catalog: Catalog) -> None:
    assert "+8 student seats" in catalog.get("small_classroom").effect_lines()
    assert "All production +2%" in catalog.get("coffee_machine").effect_lines()
    assert "Click power x2" in catalog.get("rubber_stamp").effect_lines()
    assert any("Clicks also earn" in e for e in catalog.get("digital_signature").effect_lines())
    assert "+€1 per click" in catalog.get("secretary").effect_lines()
    assert "Admin Office output x2" in catalog.get("triplicate_forms").effect_lines()
