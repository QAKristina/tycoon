"""Random university events: definitions, effects and the event engine.

An event has an immediate ``Effect`` and optionally a set of ``EventChoice``
responses. Choice prices are expressed in "seconds of your current income" so
events stay relevant from the first classroom to the Mega-Dome, and they are
fixed (stored on the record) at the moment the event appears.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from app.domain.enums import EventStatus, Topic
from app.domain.errors import EventNotFound, InvalidChoice
from app.domain.interfaces import RandomSource
from app.domain.models import ChoiceOption, EventRecord, GameState, Modifier
from app.domain.values import Cost
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.context import GameContext
from app.game.observer import EventBus
from app.game.production import ProductionCalculator
from app.game.progression import rank_state


@dataclass(frozen=True, slots=True)
class ModifierSpec:
    target: str
    factor: float
    duration: float
    label: str


@dataclass(frozen=True, slots=True)
class Effect:
    """Consequences of an event or of a choice. All fields are optional."""

    message: str = ""
    budget_seconds: float = 0.0  # gain (or lose) N seconds of current €/s
    knowledge_seconds: float = 0.0
    budget_fraction: float = 0.0  # e.g. -0.05 = lose 5% of current budget
    reputation: float = 0.0  # flat reputation change
    reputation_fraction: float = 0.0
    students_fraction: float = 0.0
    modifiers: tuple[ModifierSpec, ...] = ()
    clear_event_modifiers: bool = False  # cancels the modifiers this event created
    grant_item: str | None = None


@dataclass(frozen=True, slots=True)
class EventChoice:
    id: str
    label: str
    description: str
    effect: Effect
    cost_seconds: float = 0.0  # price in seconds of €/s production
    min_cost: float = 0.0
    success_chance: float = 1.0
    failure: Effect | None = None

    def price(self, budget_rate: float) -> Cost:
        if self.cost_seconds <= 0 and self.min_cost <= 0:
            return Cost()
        return Cost(budget=round(max(self.min_cost, budget_rate * self.cost_seconds)))


def _always(_: GameState) -> bool:
    return True


@dataclass(frozen=True, slots=True)
class EventDefinition:
    key: str
    title: str
    description: str
    icon: str
    effect: Effect = Effect()
    choices: tuple[EventChoice, ...] = ()
    default_choice: str | None = None  # applied automatically when the player ignores it
    weight: float = 1.0
    condition: Callable[[GameState], bool] = _always
    weight_bonus: Callable[[GameState], float] = field(default=lambda _: 0.0)

    def __post_init__(self) -> None:
        if self.choices:
            ids = {c.id for c in self.choices}
            if self.default_choice not in ids:
                raise ValueError(f"{self.key}: default choice must be one of {ids}")
            default = next(c for c in self.choices if c.id == self.default_choice)
            if default.cost_seconds or default.min_cost:
                raise ValueError(f"{self.key}: the default choice must be free")

    def choice(self, choice_id: str) -> EventChoice:
        for choice in self.choices:
            if choice.id == choice_id:
                return choice
        raise InvalidChoice(f"'{choice_id}' is not a valid response to this event.")

    def weight_for(self, state: GameState) -> float:
        return self.weight + self.weight_bonus(state)


class EventRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, EventDefinition] = {}

    def register(self, definition: EventDefinition) -> EventDefinition:
        if definition.key in self._definitions:
            raise ValueError(f"Duplicate event: {definition.key}")
        self._definitions[definition.key] = definition
        return definition

    def get(self, key: str) -> EventDefinition:
        return self._definitions[key]

    def __iter__(self) -> Iterator[EventDefinition]:
        return iter(self._definitions.values())

    def eligible(self, state: GameState) -> Iterator[EventDefinition]:
        return (d for d in self if d.condition(state))


def event_id(state: GameState) -> str:
    """Deterministic, globally unique event id: hash of the player id and an event counter.

    (A random ``uuid4`` would make two runs with the same seed differ.)
    """
    number = sum(state.stats.event_counts.values())
    return hashlib.sha256(f"{state.player_id}:{number}".encode()).hexdigest()[:32]


class EventEngine:
    """Spawns, resolves and expires random events for one game context."""

    def __init__(
        self,
        registry: EventRegistry,
        catalog: Catalog,
        calculator: ProductionCalculator,
        balance: Balance,
        rng: RandomSource,
        bus: EventBus,
    ) -> None:
        self._registry = registry
        self._catalog = catalog
        self._calculator = calculator
        self._balance = balance
        self._rng = rng
        self._bus = bus

    def use_random(self, rng: RandomSource) -> None:
        """Swap the random source (planner rollouts replay the same futures per action)."""
        self._rng = rng

    # ------------------------------------------------------------------ scheduling

    def schedule_next(self, ctx: GameContext) -> None:
        frequency = rank_state(ctx.state.rank).event_frequency
        delay = self._rng.uniform(
            self._balance.event_min_interval, self._balance.event_max_interval
        )
        ctx.state.next_event_at = ctx.now + delay / frequency

    def maybe_trigger(self, ctx: GameContext) -> EventRecord | None:
        state = ctx.state
        if state.pending_event is not None or ctx.now < state.next_event_at:
            return None
        self.schedule_next(ctx)
        eligible = list(self._registry.eligible(state))
        if not eligible:
            return None
        definition = self._rng.weighted_choice(eligible, [d.weight_for(state) for d in eligible])
        return self.trigger(ctx, definition)

    # ------------------------------------------------------------------ lifecycle

    def trigger(self, ctx: GameContext, definition: EventDefinition) -> EventRecord:
        state = ctx.state
        record = EventRecord(
            id=event_id(state),
            key=definition.key,
            title=definition.title,
            description=definition.description,
            icon=definition.icon,
            status=EventStatus.PENDING if definition.choices else EventStatus.INSTANT,
            created_at=ctx.now,
        )
        if definition.choices:
            budget_rate = max(0.0, self._calculator.rates(state, ctx.now).budget)
            record.expires_at = ctx.now + self._balance.event_choice_timeout
            record.choices = [
                ChoiceOption(c.id, c.label, c.description, c.price(budget_rate))
                for c in definition.choices
            ]
        state.events.append(record)
        state.stats.event_counts[definition.key] = (
            state.stats.event_counts.get(definition.key, 0) + 1
        )
        record.outcome = self._apply(ctx, definition.effect, record) or None
        self._trim_history(state)
        ctx.notify("event", definition.title, definition.description, definition.icon)
        self._bus.publish(Topic.EVENT_STARTED, ctx, event=record.id)
        self._bus.publish(Topic.RESOURCES_CHANGED, ctx)
        return record

    def resolve(self, ctx: GameContext, event_id: str, choice_id: str) -> EventRecord:
        state = ctx.state
        record = state.find_event(event_id)
        if record is None or not record.is_pending:
            raise EventNotFound("This crisis is already over (or never happened).")
        definition = self._registry.get(record.key)
        choice = definition.choice(choice_id)
        option = next(o for o in record.choices if o.id == choice_id)
        state.wallet.pay(option.cost)  # raises InsufficientResources

        success = choice.success_chance >= 1 or self._rng.random() < choice.success_chance
        effect = choice.effect if success or choice.failure is None else choice.failure
        self._finish(ctx, record, choice, effect, EventStatus.RESOLVED)
        state.stats.events_resolved += 1
        return record

    def expire_overdue(self, ctx: GameContext) -> None:
        for record in list(ctx.state.events):
            if record.is_pending and record.expires_at is not None and ctx.now >= record.expires_at:
                definition = self._registry.get(record.key)
                choice = definition.choice(definition.default_choice or "")
                self._finish(ctx, record, choice, choice.effect, EventStatus.EXPIRED)

    def _finish(
        self,
        ctx: GameContext,
        record: EventRecord,
        choice: EventChoice,
        effect: Effect,
        status: EventStatus,
    ) -> None:
        record.status = status
        record.chosen = choice.id
        message = self._apply(ctx, effect, record)
        record.outcome = message or record.outcome
        key = f"{record.key}:{choice.id}"
        ctx.state.stats.choice_counts[key] = ctx.state.stats.choice_counts.get(key, 0) + 1
        prefix = "Ignored. " if status is EventStatus.EXPIRED else ""
        ctx.notify("event_result", record.title, prefix + (message or choice.label), record.icon)
        self._bus.publish(Topic.EVENT_RESOLVED, ctx, event=record.id, choice=choice.id)
        self._bus.publish(Topic.RESOURCES_CHANGED, ctx)

    # ------------------------------------------------------------------ effects

    def _apply(self, ctx: GameContext, effect: Effect, record: EventRecord) -> str:
        state, wallet = ctx.state, ctx.state.wallet
        report = self._calculator.report(state, ctx.now)
        source = f"event:{record.id}"

        if effect.clear_event_modifiers:
            state.modifiers = [m for m in state.modifiers if m.source != source]
        for spec in effect.modifiers:
            state.modifiers.append(
                Modifier(source, spec.label, spec.target, spec.factor, ctx.now + spec.duration)
            )

        budget_gain = max(0.0, report.total.budget) * effect.budget_seconds
        budget_gain += wallet.budget * effect.budget_fraction
        knowledge_gain = report.total.knowledge * effect.knowledge_seconds
        wallet.budget = max(0.0, wallet.budget + budget_gain)
        wallet.knowledge = max(0.0, wallet.knowledge + knowledge_gain)
        if budget_gain > 0:
            state.stats.lifetime_budget += budget_gain
        if knowledge_gain > 0:
            state.stats.lifetime_knowledge += knowledge_gain

        rep_change = effect.reputation + wallet.reputation * effect.reputation_fraction
        wallet.reputation = max(0.0, wallet.reputation + rep_change)

        if effect.students_fraction:
            change = wallet.students * effect.students_fraction
            if change > 0:
                change = min(change, max(0.0, report.capacity - wallet.students))
            wallet.students = max(1.0, wallet.students + change)
            state.stats.peak_students = max(state.stats.peak_students, wallet.students)

        if effect.grant_item and effect.grant_item in self._catalog:
            state.items[effect.grant_item] = state.level(effect.grant_item) + 1
        return effect.message

    def _trim_history(self, state: GameState) -> None:
        limit = self._balance.history_limit
        if len(state.events) <= limit:
            return
        keep = sorted(state.events, key=lambda e: (e.is_pending, e.created_at), reverse=True)[
            :limit
        ]
        state.events = sorted(keep, key=lambda e: e.created_at)
