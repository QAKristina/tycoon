"""Engine-level tests: commands, observers, progression and achievements."""

from itertools import pairwise
from unittest.mock import Mock

import pytest

from app.domain.enums import RankId, Topic
from app.domain.errors import InsufficientResources, InvalidQuantity, UnknownItem
from app.game.builders import GameStateBuilder
from app.game.context import GameContext
from app.game.engine import GameEngine
from app.game.observer import EventBus
from app.game.progression import (
    DepartmentCoordinator,
    Requirement,
    StudentRepresentative,
    UniversityEmperor,
    all_ranks,
    rank_state,
)


def test_new_game_matches_the_story(engine: GameEngine) -> None:
    state = engine.new_game("a" * 32, "Test U", now=0)
    assert state.wallet.students == 1
    assert state.items == {"small_classroom": 1, "lecturer": 1}
    assert state.rank is RankId.STUDENT_REPRESENTATIVE
    assert state.click_tokens == engine.balance.click_burst


def test_click_earns_money_and_is_rate_limited(engine: GameEngine) -> None:
    state = engine.new_game("a" * 32, "Test U", now=0)
    outcome = engine.click(state, 30, now=0)
    assert outcome.result.data["accepted"] == 30
    assert state.wallet.budget == pytest.approx(10 + 30)
    # Only 10 tokens left in the bucket: an auto-clicker gets throttled.
    outcome = engine.click(state, 50, now=0)
    assert outcome.result.data == {"accepted": 10, "rejected": 40, "earned": 10.0}
    assert state.stats.total_clicks == 40


def test_click_batch_size_is_validated(engine: GameEngine) -> None:
    state = engine.new_game("a" * 32, "Test U", now=0)
    with pytest.raises(InvalidQuantity):
        engine.click(state, 0, now=0)
    with pytest.raises(InvalidQuantity):
        engine.click(state, 10_000, now=0)


def test_purchase_deducts_cost_and_adds_item(engine: GameEngine, builder: GameStateBuilder) -> None:
    state = builder.with_budget(100).build()
    outcome = engine.purchase(state, "small_classroom", 2, now=0)
    assert state.level("small_classroom") == 2
    assert state.wallet.budget == pytest.approx(100 - 15 - 15 * 1.15)
    assert "2 x Small Classroom" in outcome.result.message


def test_purchase_max_buys_as_many_as_affordable(
    engine: GameEngine, builder: GameStateBuilder
) -> None:
    state = builder.with_budget(1000).build()
    engine.purchase(state, "small_classroom", "max", now=0)
    owned = state.level("small_classroom")
    assert owned > 10
    next_price = engine.catalog.get("small_classroom").cost_for(owned).budget
    assert state.wallet.budget < next_price


def test_purchase_errors(engine: GameEngine, builder: GameStateBuilder) -> None:
    state = builder.with_budget(1).build()
    with pytest.raises(InsufficientResources):
        engine.purchase(state, "library", 1, now=0)
    with pytest.raises(InsufficientResources):
        engine.purchase(state, "library", "max", now=0)
    with pytest.raises(UnknownItem):
        engine.purchase(state, "teleporter", 1, now=0)
    assert state.wallet.budget == 1


def test_event_bus_notifies_subscribers_with_mock() -> None:
    bus = EventBus()
    handler = Mock()
    bus.subscribe(handler, Topic.CLICKED)
    ctx = GameContext(GameStateBuilder("x", 0).build(), now=0)
    bus.publish(Topic.CLICKED, ctx, clicks=3)
    bus.publish(Topic.ITEM_PURCHASED, ctx)
    handler.assert_called_once()
    event = handler.call_args.args[0]
    assert event.topic is Topic.CLICKED
    assert event.data == {"clicks": 3}


def test_purchase_publishes_item_purchased(engine: GameEngine, builder: GameStateBuilder) -> None:
    handler = Mock()
    engine.bus.subscribe(handler, Topic.ITEM_PURCHASED)
    engine.purchase(builder.with_budget(100).build(), "small_classroom", 1, now=0)
    assert handler.call_args.args[0].data == {"item": "small_classroom", "quantity": 1}


def test_promotion_happens_through_the_observer(
    engine: GameEngine, builder: GameStateBuilder
) -> None:
    state = builder.with_students(250).with_reputation(70).with_item("small_classroom").build()
    ctx = engine.sync(state, now=1)
    # Two promotions in one go: Coordinator then Dean.
    assert state.rank is RankId.DEAN
    titles = [n.title for n in ctx.notifications if n.kind == "rank"]
    assert titles == ["Promoted to Department Coordinator!", "Promoted to Dean!"]
    assert "deans_list" in state.achievements


def test_achievements_unlock_once(engine: GameEngine, builder: GameStateBuilder) -> None:
    state = builder.with_budget(100).with_item("small_classroom").build()
    outcome = engine.purchase(state, "small_classroom", 1, now=0)
    assert "first_classroom" in state.achievements
    assert any("First Classroom" in n.title for n in outcome.notifications)
    outcome = engine.purchase(state, "small_classroom", 1, now=0)
    assert not any("First Classroom" in n.title for n in outcome.notifications)


def test_rank_states_form_a_chain() -> None:
    ranks = all_ranks()
    assert [r.rank_id for r in ranks] == list(RankId)
    for current, nxt in pairwise(ranks):
        assert type(current.next_rank()) is type(nxt)
        assert nxt.production_bonus > current.production_bonus
    assert UniversityEmperor().next_rank() is None
    assert isinstance(rank_state(RankId.STUDENT_REPRESENTATIVE), StudentRepresentative)


def test_rank_progress(builder: GameStateBuilder) -> None:
    state = builder.with_students(10).with_reputation(3).build()
    assert StudentRepresentative().progress_to_next(state) == pytest.approx(10 / 25)
    assert not StudentRepresentative().can_promote(state)
    assert UniversityEmperor().progress_to_next(state) == 1.0
    assert Requirement().progress(state) == 1.0
    assert isinstance(StudentRepresentative().next_rank(), DepartmentCoordinator)


def test_snapshot_explains_locks_and_costs(engine: GameEngine, builder: GameStateBuilder) -> None:
    state = builder.with_budget(20).with_item("small_classroom").build()
    snap = engine.snapshot(state, now=0)
    items = {i.id: i for i in snap.items}
    assert items["small_classroom"].affordable
    assert items["small_classroom"].next_cost.budget == pytest.approx(15 * 1.15)
    assert not items["computer_lab"].unlocked
    assert "Department Coordinator" in (items["computer_lab"].locked_reason or "")
    assert items["triplicate_forms"].locked_reason == "Requires 'Faster Approvals' first."
    assert snap.rank.next_title == "Department Coordinator"
    assert {b.name for b in snap.research_branches} >= {"Administration", "Caffeine"}
