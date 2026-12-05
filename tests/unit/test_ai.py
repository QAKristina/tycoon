"""AI Rector: planner, providers, guard proxy (fallbacks), cadence and service."""

from __future__ import annotations

import copy
import json
import threading
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.ai.content import clean, violation
from app.ai.observation import Observation, build_observation, validate_observation
from app.ai.planner import PlannerConfig, RolloutPlanner
from app.ai.providers import (
    GuardedRector,
    OllamaRector,
    PlannerRector,
    ProviderError,
)
from app.ai.rector import AIRector, DecisionCadence
from app.ai.schemas import RectorDecision
from app.ai.service import DecisionNotFound, RectorService
from app.domain.enums import AiMode, DecisionStatus
from app.domain.models import GameState
from app.game.engine import GameEngine
from app.game.factory import create_engine
from app.game.services import GameService
from app.infrastructure.repositories.memory_repository import InMemoryGameRepository
from app.infrastructure.repositories.session_repository import InMemorySessionRepository
from app.infrastructure.unit_of_work import InMemoryUnitOfWork
from tests.conftest import FakeClock

PID = "a" * 32
FAST = PlannerConfig(rollouts=2, horizon=300, step=60)


def rich_state(engine: GameEngine) -> GameState:
    state = engine.new_game(PID, "AI U", now=0.0)
    state.wallet.budget = 50_000
    state.wallet.knowledge = 2_000
    state.next_event_at = 1e9
    engine.sync(state, 1.0)
    return state


def observe(engine: GameEngine, state: GameState) -> Observation:
    planner = RolloutPlanner(FAST)
    ranked = planner.rank(state, 1.0, engine.legal_actions(state, 1.0))
    return build_observation(engine, state, 1.0, ranked)


@pytest.fixture
def engine() -> GameEngine:
    return create_engine(seed=5)


@pytest.fixture
def obs(engine: GameEngine) -> Observation:
    return observe(engine, rich_state(engine))


# --------------------------------------------------------------------------- planner


def test_planner_is_deterministic_and_ranks_wait_against_purchases(engine: GameEngine) -> None:
    state = rich_state(engine)
    actions = engine.legal_actions(state, 1.0)
    first = RolloutPlanner(FAST).rank(state, 1.0, actions)
    second = RolloutPlanner(FAST).rank(state, 1.0, actions)
    assert [(s.action.id, s.score) for s in first] == [(s.action.id, s.score) for s in second]
    assert any(s.action.id == "wait" for s in first)  # idling is scored like any action
    assert first[0].score > 0, "with €50k in the bank something beats waiting"


def test_planner_does_not_modify_the_real_state(engine: GameEngine) -> None:
    state = rich_state(engine)
    before = (state.wallet.budget, dict(state.items), state.last_tick_at)
    RolloutPlanner(FAST).rank(state, 1.0, engine.legal_actions(state, 1.0))
    assert (state.wallet.budget, dict(state.items), state.last_tick_at) == before


def test_shortlist_keeps_wait_events_and_both_ends_of_the_price_range(engine: GameEngine) -> None:
    state = rich_state(engine)
    state.wallet.budget = 1e9
    state.wallet.knowledge = 1e9
    actions = engine.legal_actions(state, 1.0)
    short = RolloutPlanner(PlannerConfig(shortlist=5)).shortlist(actions)
    buys = [a for a in short if a.kind not in ("wait", "event")]
    assert 5 <= len(buys) <= 7  # 2 cheapest + 3 biggest + up to 2 milestone upgrades
    assert any(a.id == "wait" for a in short)


def test_observation_v2_is_valid_compact_and_lists_only_legal_actions(
    obs: Observation, engine: GameEngine
) -> None:
    payload = obs.payload
    model = validate_observation(payload)  # Pydantic: the contract holds
    assert model.observation_version == 2
    assert payload["rank"]["current"] == "Student Representative"
    assert payload["resources"]["student_capacity"] > 0
    assert {b["id"] for b in payload["buildings"]} == {"small_classroom"}
    assert payload["staff"][0]["id"] == "lecturer" and payload["staff"][0]["level"] == 1
    assert 2 <= len(payload["legal_actions"]) <= 9
    assert "wait" in obs.legal_ids
    assert all(a["id"] in obs.legal_ids for a in payload["legal_actions"])
    assert len(obs.text) < 3_200  # token budget: roughly 400-800 tokens
    # Every listed action that is affordable really works in the engine.
    state = rich_state(engine)
    for scored in obs.ranked:
        if scored.action.valid:
            engine.apply(copy.deepcopy(state), scored.action.id, 1.0)


def test_old_or_unknown_observation_versions_fail_loudly(obs: Observation) -> None:
    with pytest.raises(ValidationError):
        validate_observation({**obs.payload, "observation_version": 1})
    with pytest.raises(ValidationError):
        validate_observation({**obs.payload, "surprise": True})


def test_busy_campus_observation_stays_within_budget() -> None:
    from app.game.builders import demo_university  # noqa: PLC0415

    engine = create_engine(seed=3)
    state = demo_university("b" * 32, 0.0)
    engine.sync(state, 1.0)
    ranked = RolloutPlanner(FAST).rank(
        state, 1.0, engine.legal_actions(state, 1.0, include_invalid=True)
    )
    observation = build_observation(engine, state, 1.0, ranked)
    validate_observation(observation.payload)
    assert len(observation.text) < 3_500, len(observation.text)  # ~850 tokens on a busy campus


# --------------------------------------------------------------------------- providers


class ScriptedProvider:
    """A fake language model that replays answers (or raises)."""

    name = "fake-llm"
    model = "fake-1b"

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls = 0

    def decide(self, observation: Observation) -> RectorDecision:
        self.calls += 1
        answer = self.answers.pop(0) if self.answers else self.answers_exhausted()
        if isinstance(answer, BaseException):
            raise answer
        if isinstance(answer, threading.Event):
            answer.wait(5)
            raise ProviderError("too late")
        return RectorDecision.model_validate(answer)

    @staticmethod
    def answers_exhausted() -> Any:
        raise AssertionError("provider called too often")


def test_planner_rector_picks_the_best_action_with_a_diary_line(obs: Observation) -> None:
    decision = PlannerRector().decide(obs)
    assert decision.action_id == obs.ranked[0].action.id
    assert decision.reasoning.startswith(f"Day {obs.day}.")
    assert violation(decision.reasoning) is None


def test_valid_llm_answer_is_used(obs: Observation) -> None:
    pick = next(iter(sorted(obs.legal_ids)))
    llm = ScriptedProvider(
        {"action_id": pick, "reasoning": "Day 1. Bold move.", "expected_effect": "x"}
    )
    guarded = GuardedRector(llm).decide(obs)
    assert guarded.decision.action_id == pick
    assert guarded.provider == "fake-llm" and not guarded.offline_brain


def test_invalid_json_gets_one_retry_then_planner(obs: Observation) -> None:
    llm = ScriptedProvider(ProviderError("bad json"), ProviderError("bad json again"))
    guarded = GuardedRector(llm, retries=1).decide(obs)
    assert llm.calls == 2
    assert guarded.provider == "planner"
    assert guarded.fallback_reason == "bad json again"


def test_retry_can_recover(obs: Observation) -> None:
    llm = ScriptedProvider(
        {"action_id": "launch_rocket", "reasoning": "Day 1. To the moon."},
        {"action_id": "wait", "reasoning": "Day 1. Fine, we wait."},
    )
    guarded = GuardedRector(llm).decide(obs)
    assert guarded.decision.action_id == "wait"
    assert guarded.provider == "fake-llm"


def test_illegal_action_falls_back_to_the_planner(obs: Observation) -> None:
    llm = ScriptedProvider(
        {"action_id": "build:mega_dome", "reasoning": "Day 1. Dome!"},
        {"action_id": "set_budget:999999999", "reasoning": "Day 1. Money!"},
    )
    guarded = GuardedRector(llm).decide(obs)
    assert guarded.provider == "planner"
    assert "illegal action" in (guarded.fallback_reason or "")
    assert guarded.decision.action_id in obs.legal_ids


def test_offensive_text_is_rejected(obs: Observation) -> None:
    llm = ScriptedProvider(
        {"action_id": "wait", "reasoning": "Day 1. Those idiots in accounting."},
        {"action_id": "wait", "reasoning": "Day 1. Like a true Balkan rector."},
    )
    guarded = GuardedRector(llm).decide(obs)
    assert guarded.provider == "planner"
    assert "content rule" in (guarded.fallback_reason or "")


def test_invented_numbers_are_rejected(obs: Observation) -> None:
    llm = ScriptedProvider(
        {"action_id": "wait", "reasoning": "Day 3. We need $14,233,581, please!"},
        {"action_id": "wait", "reasoning": "Day 3. Patience pays off."},
    )
    guarded = GuardedRector(llm).decide(obs)
    assert guarded.provider == "fake-llm" and llm.calls == 2
    assert guarded.decision.reasoning == "Day 3. Patience pays off."


def test_timeout_falls_back_and_trips_the_circuit_breaker(obs: Observation) -> None:
    hang = threading.Event()
    llm = ScriptedProvider(hang)
    now = [0.0]
    brain = GuardedRector(llm, timeout=0.05, cooldown=60, clock=lambda: now[0])
    guarded = brain.decide(obs)
    hang.set()
    assert guarded.provider == "planner"
    assert "timeout" in (guarded.fallback_reason or "")
    assert not brain.online
    # While the breaker is open the language model is not even called.
    again = brain.decide(obs)
    assert again.offline_brain and llm.calls == 1
    now[0] = 61.0
    assert brain.online


def test_no_language_model_means_planner_without_fallback_flag(obs: Observation) -> None:
    guarded = GuardedRector(None).decide(obs)
    assert guarded.provider == "planner" and guarded.fallback_reason is None


def test_ollama_provider_sends_the_schema_and_parses_the_answer(obs: Observation) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        content = json.dumps(
            {"action_id": "wait", "reasoning": "Day 1. Patience.", "expected_effect": "Savings"}
        )
        return httpx.Response(200, json={"message": {"content": content}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    rector = OllamaRector("http://ollama:11434", "tiny:1b", client=client)
    decision = rector.decide(obs)
    assert decision.action_id == "wait"
    assert seen["model"] == "tiny:1b" and seen["stream"] is False
    assert seen["format"]["required"] == ["action_id", "reasoning", "expected_effect"]
    assert json.loads(seen["messages"][1]["content"]) == obs.payload


def test_ollama_down_is_reported_and_falls_back(obs: Observation) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    rector = OllamaRector("http://ollama:11434", "tiny:1b", client=client)
    assert rector.health() == (False, "Ollama is not reachable.")
    guarded = GuardedRector(rector).decide(obs)
    assert guarded.provider == "planner" and "unreachable" in (guarded.fallback_reason or "")


def test_ollama_garbage_is_a_provider_error(obs: Observation) -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"message": {"content": "not json"}})
        )
    )
    with pytest.raises(ProviderError):
        OllamaRector("http://x", "m", client=client).decide(obs)


def test_ollama_health_checks_the_model() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"models": [{"name": "llama3.2:3b"}]})
        )
    )
    assert OllamaRector("http://x", "llama3.2:3b", client=client).health()[0]
    assert not OllamaRector("http://x", "qwen2.5:7b", client=client).health()[0]


def test_clean_limits_length() -> None:
    assert clean("word " * 200, 50).endswith("…")
    assert len(clean("word " * 200, 50)) <= 50


@pytest.mark.parametrize(
    ("text", "blocked"),
    [
        ("Hired an IT technician. Hello, Wi-Fi!", False),
        ("The shell script works", False),
        ("A very Serbian decision", True),
        ("what the hell", True),
        ("Approved by UDG", True),
    ],
)
def test_blocklist(text: str, blocked: bool) -> None:
    assert (violation(text) is not None) is blocked


# --------------------------------------------------------------------------- cadence


def test_cadence_triggers(engine: GameEngine) -> None:
    cadence = DecisionCadence(interval=25)
    state = rich_state(engine)
    assert cadence.reason(None, state, 1.0) == "first look"
    rector = AIRector(engine, RolloutPlanner(FAST), GuardedRector(None))
    turn = rector.think(state, 1.0)
    memory = cadence.remember(state, 1.0, turn)
    assert cadence.reason(memory, state, 10.0) is None
    assert cadence.reason(memory, state, 26.0) == "routine"
    if memory.next_cost is not None:
        state.wallet.budget = memory.next_cost + 1
        assert cadence.reason(memory, state, 10.0) == "budget"


# --------------------------------------------------------------------------- service


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(1_000.0)


@pytest.fixture
def services(clock: FakeClock) -> tuple[GameService, RectorService]:
    repo, sessions = InMemoryGameRepository(), InMemorySessionRepository()

    def uow() -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(repo, sessions)

    engine = create_engine(seed=9)
    games = GameService(uow, engine, clock, id_factory=lambda: PID)
    counter = iter(range(10_000))
    rector = RectorService(
        games,
        uow,
        AIRector(engine, RolloutPlanner(FAST), GuardedRector(None)),
        DecisionCadence(25),
        clock,
        id_factory=lambda: f"{next(counter):032x}",
    )
    games.create_player("Rector U")
    return games, rector


def _make_rich(games: GameService) -> None:
    from app.domain.models import Wallet  # noqa: PLC0415

    with games._uow_factory() as uow:  # test-only shortcut
        state = uow.games.get(PID)
        assert state is not None
        state.wallet = Wallet(budget=80_000, knowledge=5_000, reputation=10, students=20)
        uow.games.save(state)


def test_ai_off_does_nothing(services: tuple[GameService, RectorService]) -> None:
    _, rector = services
    assert rector.run_turn(PID) is None
    assert rector.status(PID).mode is AiMode.OFF


def test_autopilot_applies_the_decision_through_the_engine(
    services: tuple[GameService, RectorService], clock: FakeClock
) -> None:
    games, rector = services
    _make_rich(games)
    rector.set_mode(PID, AiMode.AUTOPILOT)
    record = rector.run_turn(PID)
    assert record is not None and record.status is DecisionStatus.APPLIED
    assert record.provider == "planner" and record.reasoning.startswith("Day ")
    if record.target:
        assert games.observe(PID, lambda s, _: s.level(record.target or "")) >= 1
    # Not due again until the interval passed...
    clock.advance(5)
    assert rector.run_turn(PID) is None
    clock.advance(30)
    assert rector.run_turn(PID) is not None
    diary = rector.status(PID).diary
    assert len(diary) == 2 and diary[0].created_at >= diary[1].created_at


def test_advisor_suggests_and_the_human_decides(
    services: tuple[GameService, RectorService],
) -> None:
    games, rector = services
    _make_rich(games)
    rector.set_mode(PID, AiMode.ADVISOR)
    record = rector.run_turn(PID)
    assert record is not None and record.status is DecisionStatus.SUGGESTED
    assert rector.status(PID).suggestion is not None
    rector.accept(PID, record.id)
    assert rector.status(PID).diary[0].status is DecisionStatus.ACCEPTED
    with pytest.raises(DecisionNotFound):
        rector.accept(PID, record.id)  # cannot be accepted twice


def test_dismiss_and_switching_off_clear_suggestions(
    services: tuple[GameService, RectorService], clock: FakeClock
) -> None:
    games, rector = services
    _make_rich(games)
    rector.set_mode(PID, AiMode.ADVISOR)
    first = rector.run_turn(PID)
    assert first is not None
    rector.dismiss(PID, first.id)
    assert rector.status(PID).suggestion is None
    rector.request_decision(PID)
    assert rector.run_turn(PID) is not None
    rector.set_mode(PID, AiMode.OFF)
    assert rector.status(PID).suggestion is None


def test_a_pending_crisis_is_always_answered_by_the_rector(engine: GameEngine) -> None:
    from app.game.event_data import EVENTS  # noqa: PLC0415

    state = rich_state(engine)
    ctx = engine.sync(state, 2.0)
    with_choices = next(d for d in EVENTS if d.choices)
    engine.events.trigger(ctx, with_choices)
    assert state.pending_event is not None
    rector = AIRector(engine, RolloutPlanner(FAST), GuardedRector(None))
    turn = rector.think(state, 2.0)
    assert turn.guarded.decision.action_id.startswith("resolve_event:")
    assert all(a.startswith("resolve_event:") for a in turn.observation.legal_ids)
