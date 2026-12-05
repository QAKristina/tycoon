"""The engine's agent API (legal_actions / apply / advance), determinism and invariants."""

from __future__ import annotations

import contextlib
import random

import pytest

from app.domain.enums import Category
from app.domain.errors import GameError, InsufficientResources, UnknownItem
from app.domain.models import GameState
from app.game.actions import UnknownAction, action_id_for, parse_action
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
    assert all(a.valid for a in actions)
    assert actions[-1].id == "wait"
    assert "build:coffee_machine" in {a.id for a in actions}
    everything = engine.legal_actions(state, 0.0, include_invalid=True)
    assert len(everything) > len(actions)
    locked = next(a for a in everything if a.id == "build:mega_dome")
    assert not locked.valid and locked.reason


def test_apply_buys_through_the_normal_validation_chain(engine: GameEngine) -> None:
    state = engine.new_game(PID, "U", now=0.0)
    state.wallet.budget = 1_000
    engine.apply(state, "build:coffee_machine", 0.0)
    assert state.level("coffee_machine") == 1
    with pytest.raises(UnknownAction):
        engine.apply(state, "hire:coffee_machine", 0.0)  # wrong verb for a building
    with pytest.raises(UnknownItem):
        engine.apply(state, "build:time_machine", 0.0)
    state.wallet.budget = 0
    with pytest.raises(InsufficientResources):
        engine.apply(state, "build:coffee_machine", 0.0)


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
        ("wait", ("wait", None)),
        ("build:library", ("build", "library")),
        ("build:library@auto", ("build", "library")),
        ("hire:lecturer", ("hire", "lecturer")),
        ("event:ignore", ("event", "ignore")),
    ],
)
def test_parse_action(action: str, expected: tuple[str, str | None]) -> None:
    assert parse_action(action) == expected


@pytest.mark.parametrize("bad", ["", "build", "build:", "fly:moon", "rm -rf"])
def test_parse_action_rejects_garbage(bad: str) -> None:
    with pytest.raises(UnknownAction):
        parse_action(bad)


def test_action_ids_follow_the_category() -> None:
    assert action_id_for(Category.STAFF, "lecturer") == "hire:lecturer"
    assert action_id_for(Category.FACULTY, "fist") == "faculty:fist"
