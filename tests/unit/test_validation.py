import pytest

from app.domain.enums import RankId
from app.domain.errors import (
    GameError,
    InsufficientResources,
    InvalidQuantity,
    ItemLocked,
    MaxLevelReached,
)
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.validation import (
    PurchaseRequest,
    PurchaseValidator,
    QuantityValidator,
    build_purchase_chain,
)

RICH = 1e15


@pytest.mark.parametrize(
    ("item_id", "quantity", "setup", "error"),
    [
        ("small_classroom", 0, {}, InvalidQuantity),
        ("small_classroom", 101, {}, InvalidQuantity),
        ("computer_lab", 1, {}, ItemLocked),  # needs Department Coordinator
        ("triplicate_forms", 1, {}, ItemLocked),  # needs Rubber Stamp 2.0
        ("rubber_stamp", 1, {"rubber_stamp": 1}, MaxLevelReached),
        ("fist", 2, {"fist": 4}, InvalidQuantity),
    ],
)
def test_chain_rejects_invalid_purchases(
    catalog: Catalog,
    builder: GameStateBuilder,
    item_id: str,
    quantity: int,
    setup: dict[str, int],
    error: type[GameError],
) -> None:
    builder.with_budget(RICH).with_knowledge(RICH)
    if item_id == "fist":
        builder.with_rank(RankId.DEPARTMENT_COORDINATOR)
    for owned_id, level in setup.items():
        builder.with_item(owned_id, level)
    state = builder.build()
    request = PurchaseRequest(state, catalog.get(item_id), quantity)
    with pytest.raises(error):
        build_purchase_chain(catalog).validate(request)


def test_chain_checks_affordability_last(catalog: Catalog, builder: GameStateBuilder) -> None:
    state = builder.with_budget(1).build()
    request = PurchaseRequest(state, catalog.get("small_classroom"), 1)
    with pytest.raises(InsufficientResources):
        build_purchase_chain(catalog).validate(request)
    # The UI chain ignores money, so the item counts as available.
    build_purchase_chain(catalog, check_affordability=False).validate(request)


def test_valid_purchase_passes(catalog: Catalog, builder: GameStateBuilder) -> None:
    state = builder.with_budget(RICH).build()
    build_purchase_chain(catalog).validate(PurchaseRequest(state, catalog.get("library"), 10))


def test_chain_links_are_called_in_order(catalog: Catalog, builder: GameStateBuilder) -> None:
    calls: list[str] = []

    class Spy(PurchaseValidator):
        def __init__(self, name: str) -> None:
            super().__init__()
            self.name = name

        def check(self, request: PurchaseRequest) -> None:
            calls.append(self.name)

    head = QuantityValidator()
    head.then(Spy("a")).then(Spy("b"))
    head.validate(PurchaseRequest(builder.build(), catalog.get("library"), 1))
    assert calls == ["a", "b"]
