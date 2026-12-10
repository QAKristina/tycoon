import pytest

from app.domain.enums import EventStatus, RankId
from app.domain.errors import EventNotFound, InsufficientResources, InvalidChoice
from app.game.balance import Balance
from app.game.builders import GameStateBuilder
from app.game.catalog import Catalog
from app.game.context import GameContext
from app.game.engine import GameEngine
from app.game.event_data import EVENTS
from app.game.events import Effect, EventChoice, EventDefinition
from tests.conftest import FakeRandom


def make_engine(catalog: Catalog, pick: str, value: float = 0.0) -> GameEngine:
    return GameEngine(catalog, Balance(), FakeRandom(value=value, pick=pick))


def rich_state(builder: GameStateBuilder) -> GameStateBuilder:
    return (
        builder.with_budget(1e6)
        .with_students(50)
        .with_reputation(100)
        .with_rank(RankId.VICE_RECTOR)
        .with_item("small_classroom", 10)
        .with_item("lecturer", 3)
        .with_item("computer_lab", 2)
        .with_item("admin_office", 5)
        .with_item("ai_professor", 1)
    )


def test_event_definitions_are_valid() -> None:
    keys = [d.key for d in EVENTS]
    assert len(keys) == len(set(keys)) >= 12
    for definition in EVENTS:
        assert definition.title and definition.description and definition.icon
        if definition.choices:
            # the default (ignore) choice must be free, otherwise ignoring could go negative
            default = definition.choice(definition.default_choice or "")
            assert default.price(1e9).is_free


def test_definition_rejects_paid_default_choice() -> None:
    with pytest.raises(ValueError, match="free"):
        EventDefinition(
            key="x",
            title="X",
            description="d",
            icon="i",
            choices=(EventChoice("pay", "Pay", "d", Effect(), cost_seconds=10),),
            default_choice="pay",
        )
    with pytest.raises(ValueError, match="default choice"):
        EventDefinition(
            key="x",
            title="X",
            description="d",
            icon="i",
            choices=(EventChoice("a", "A", "d", Effect()),),
            default_choice="b",
        )


@pytest.mark.parametrize("definition", list(EVENTS), ids=lambda d: d.key)
def test_every_event_and_every_choice_can_be_played(
    catalog: Catalog, builder: GameStateBuilder, definition: EventDefinition
) -> None:
    for choice in definition.choices or (None,):
        engine = make_engine(catalog, definition.key)
        state = rich_state(GameStateBuilder("p" * 32, now=0.0).first_event_after(0)).build()
        ctx = engine.sync(state, now=1)
        record = state.events[-1]
        assert record.key == definition.key
        assert any(n.kind == "event" for n in ctx.notifications)
        if choice is None:
            assert record.status is EventStatus.INSTANT
            continue
        engine.resolve_event(state, record.id, choice.id, now=2)
        assert record.status is EventStatus.RESOLVED
        assert record.chosen == choice.id
        w = state.wallet
        assert min(w.budget, w.knowledge, w.reputation) >= 0 and w.students >= 1


def test_events_follow_the_schedule(catalog: Catalog, builder: GameStateBuilder) -> None:
    engine = make_engine(catalog, "deadline_panic")
    state = builder.first_event_after(50).build()
    engine.sync(state, now=10)
    assert state.events == []
    engine.sync(state, now=60)
    assert [e.key for e in state.events] == ["deadline_panic"]
    assert state.next_event_at == pytest.approx(60 + Balance().event_min_interval)
    assert {m.target for m in state.modifiers} == {"click", "budget"}


def test_no_new_event_while_one_is_pending(catalog: Catalog, builder: GameStateBuilder) -> None:
    engine = make_engine(catalog, "lost_documents")
    state = builder.first_event_after(0).build()
    engine.sync(state, now=1)
    assert state.pending_event is not None
    state.next_event_at = 0
    engine.sync(state, now=2)
    assert len(state.events) == 1


def test_resolving_clears_event_modifiers(catalog: Catalog, builder: GameStateBuilder) -> None:
    engine = make_engine(catalog, "professor_disappeared")
    state = rich_state(builder.first_event_after(0)).build()
    engine.sync(state, now=1)
    record = state.pending_event
    assert record is not None
    assert any(m.target == "tag:staff" for m in state.modifiers)
    budget_before = state.wallet.budget
    engine.resolve_event(state, record.id, "substitute", now=2)
    assert not any(m.target == "tag:staff" for m in state.modifiers)
    assert state.wallet.budget < budget_before + 1000  # paid the substitute
    assert state.stats.events_resolved == 1


def test_chance_based_choice_uses_the_failure_branch(
    catalog: Catalog, builder: GameStateBuilder
) -> None:
    engine = make_engine(catalog, "internet_down", value=0.99)  # 0.99 > 50% -> fail
    state = rich_state(builder.first_event_after(0)).build()
    engine.sync(state, now=1)
    record = state.pending_event
    assert record is not None
    engine.resolve_event(state, record.id, "restart", now=2)
    assert record.outcome == "The restart did not help. IT is still on it."
    assert any(m.target == "tag:lab" for m in state.active_modifiers(3))


def test_ignored_event_expires_with_default_choice(
    catalog: Catalog, builder: GameStateBuilder
) -> None:
    engine = make_engine(catalog, "student_protest")
    state = rich_state(builder.first_event_after(0)).build()
    engine.sync(state, now=1)
    record = state.pending_event
    assert record is not None
    reputation = state.wallet.reputation
    ctx = engine.sync(state, now=1 + Balance().event_choice_timeout + 1)
    assert record.status is EventStatus.EXPIRED
    assert record.chosen == "postpone"
    assert state.wallet.reputation < reputation
    assert any(n.message.startswith("Ignored.") for n in ctx.notifications)


def test_resolve_errors(catalog: Catalog, builder: GameStateBuilder) -> None:
    engine = make_engine(catalog, "student_protest")
    state = rich_state(builder.first_event_after(0)).build()
    engine.sync(state, now=1)
    record = state.pending_event
    assert record is not None
    with pytest.raises(EventNotFound):
        engine.resolve_event(state, "nope", "council", now=2)
    with pytest.raises(InvalidChoice):
        engine.resolve_event(state, record.id, "dance", now=2)
    state.wallet.budget = 0
    with pytest.raises(InsufficientResources):
        engine.resolve_event(state, record.id, "council", now=2)
    engine.resolve_event(state, record.id, "working_group", now=2)
    with pytest.raises(EventNotFound):
        engine.resolve_event(state, record.id, "working_group", now=3)


def test_choice_price_scales_with_income() -> None:
    choice = EventChoice("c", "C", "d", Effect(), cost_seconds=60, min_cost=40)
    assert choice.price(0.1).budget == 40
    assert choice.price(100).budget == 6000


def test_history_is_trimmed(catalog: Catalog, builder: GameStateBuilder) -> None:
    engine = make_engine(catalog, "wifi_password")
    state = builder.build()
    definition = EVENTS.get("wifi_password")
    for i in range(Balance().history_limit + 10):
        engine.events.trigger(GameContext(state, now=float(i)), definition)
    assert len(state.events) == Balance().history_limit
    assert state.events[-1].created_at == Balance().history_limit + 9
    assert state.stats.event_counts["wifi_password"] == Balance().history_limit + 10


def test_rector_coffee_grants_a_machine_and_costs_budget(
    catalog: Catalog, builder: GameStateBuilder
) -> None:
    engine = make_engine(catalog, "rector_coffee")
    state = builder.with_budget(1000).first_event_after(0).build()
    engine.sync(state, now=0.0001)
    assert state.level("coffee_machine") == 1
    assert state.wallet.budget == pytest.approx(950, rel=1e-3)
