"""The engine's agent API (legal_actions / apply / advance), determinism and invariants."""

from __future__ import annotations

import contextlib
import random

import pytest

from app.domain.enums import Category
from app.domain.errors import GameError, InsufficientResources, UnknownItem
from app.domain.models import GameState
from app.game.actions import ParsedAction, UnknownAction, first_level_action, parse_action
from app.game.engine import GameEngine
from app.game.factory import create_engine, headless_balance

PID = "d" * 32


def play(engine: GameEngine, seconds: float, choose: random.Random) -> GameState:
    """Advance in 30 s steps; at each step take one random valid action."""
    state = engine.new_game(PID, "Determinism U", now=0.0)
    now = 0.0
    while now < seconds:
        now += 30
        engine.sync(state, now)
        actions = engine.legal_actions(state, now)
        engine.apply(state, choose.choice(actions).id, now)
    return state


def fingerprint(state: GameState) -> tuple[object, ...]:
    w = state.wallet
    return (
        round(w.budget, 6),
        round(w.knowledge, 6),
        round(w.reputation, 6),
        round(w.students, 6),
        state.rank,
        sorted(state.items.items()),
        [(e.id, e.key, e.chosen, e.status) for e in state.events],
        sorted(state.achievements),
    )


def test_same_seed_and_same_commands_give_the_same_game() -> None:
    a = play(create_engine(seed=7), 3600, random.Random(1))
    b = play(create_engine(seed=7), 3600, random.Random(1))
    assert fingerprint(a) == fingerprint(b)
    assert a.events, "an hour of play should contain random events"


def test_different_seeds_give_different_event_histories() -> None:
    a = play(create_engine(seed=1), 3600, random.Random(1))
    b = play(create_engine(seed=2), 3600, random.Random(1))
    assert [e.key for e in a.events] != [e.key for e in b.events]


@pytest.mark.parametrize("seed", range(8))
def test_random_play_never_produces_negative_resources(seed: int) -> None:
    engine = create_engine(seed=seed, balance=headless_balance(30))
    chooser = random.Random(seed)
    state = engine.new_game(PID, "Chaos U", now=0.0)
    now = 0.0
    for _ in range(240):  # two hours, one random action per 30 s
        now += 30
        engine.sync(state, now)
        actions = engine.legal_actions(state, now, include_invalid=True)
        # Invalid actions must be refused, never half-applied.
        with contextlib.suppress(GameError):
            engine.apply(state, chooser.choice(actions).id, now)
        w = state.wallet
        assert min(w.budget, w.knowledge, w.reputation) >= 0
        assert w.students >= 1


def test_legal_actions_lists_only_valid_actions_by_default(engine: GameEngine) -> None:
    state = engine.new_game(PID, "U", now=0.0)
    assert [a.id for a in engine.legal_actions(state, 0.0)] == ["wait"]  # €10: nothing affordable
    state.wallet.budget = 1_000
    actions = engine.legal_actions(state, 0.0)
    ids = {a.id for a in actions}
    assert all(a.valid for a in actions)
    assert actions[-1].id == "wait"
    assert {"unlock:coffee_machine", "hire:teaching_assistant", "upgrade:small_classroom:+1"} <= ids
    assert "upgrade:small_classroom:+9" in ids  # exactly to the level-10 milestone
    everything = engine.legal_actions(state, 0.0, include_invalid=True)
    locked = next(a for a in everything if a.id == "unlock:mega_dome")
    assert not locked.valid and locked.reason and not locked.blocked_by_cost


def test_bulk_and_milestone_actions_charge_the_exact_geometric_sum(engine: GameEngine) -> None:
    state = engine.new_game(PID, "U", now=0.0)
    state.wallet.budget = 10_000
    actions = {a.id: a for a in engine.legal_actions(state, 0.0)}
    to_milestone = actions["upgrade:small_classroom:+9"]
    assert to_milestone.reaches_milestone and to_milestone.level_after == 10
    expected = engine.catalog.get("small_classroom").cost_for(1, 9).budget
    assert to_milestone.cost.budget == pytest.approx(expected)
    engine.apply(state, to_milestone.id, 0.0)
    assert state.level("small_classroom") == 10
    assert state.wallet.budget == pytest.approx(10_000 - expected, abs=0.01)


def test_apply_runs_through_the_normal_validation_chain(engine: GameEngine) -> None:
    state = engine.new_game(PID, "U", now=0.0)
    state.wallet.budget = 1_000
    engine.apply(state, "unlock:coffee_machine", 0.0)
    assert state.level("coffee_machine") == 1
    with pytest.raises(UnknownAction):
        engine.apply(state, "unlock:coffee_machine", 0.0)  # already built: upgrade instead
    with pytest.raises(UnknownAction):
        engine.apply(state, "hire:library", 0.0)  # a building cannot be hired
    with pytest.raises(UnknownAction):
        engine.apply(state, "upgrade:library:+1", 0.0)  # not built yet
    with pytest.raises(UnknownItem):
        engine.apply(state, "unlock:time_machine", 0.0)
    state.wallet.budget = 0
    with pytest.raises(InsufficientResources):
        engine.apply(state, "upgrade:coffee_machine:+1", 0.0)


def test_wait_and_advance_let_time_pass(engine: GameEngine) -> None:
    state = engine.new_game(PID, "U", now=0.0)
    engine.apply(state, "wait", 10.0)
    assert state.last_tick_at == 10.0
    engine.advance(state, 50)
    assert state.last_tick_at == 60.0
    assert state.wallet.budget > 10


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("wait", ParsedAction("wait")),
        ("unlock:library", ParsedAction("unlock", "library", 1)),
        ("hire:lecturer", ParsedAction("hire", "lecturer", 1)),
        ("upgrade:library:+10", ParsedAction("upgrade", "library", 10)),
        ("resolve_event:abc:ignore", ParsedAction("resolve_event", "ignore", 0, "abc")),
    ],
)
def test_parse_action(action: str, expected: ParsedAction) -> None:
    assert parse_action(action) == expected


@pytest.mark.parametrize(
    "bad",
    ["", "build:library", "upgrade:library", "upgrade:library:+0", "upgrade:library:+101",
     "upgrade:library:10", "unlock:", "fly:moon", "library@auto", "rm -rf"],
)  # fmt: skip
def test_parse_action_rejects_garbage(bad: str) -> None:
    with pytest.raises(UnknownAction):
        parse_action(bad)


def test_first_level_action_follows_the_category() -> None:
    assert first_level_action(Category.STAFF, "lecturer") == "hire:lecturer"
    assert first_level_action(Category.FACULTY, "fist") == "unlock:fist"
