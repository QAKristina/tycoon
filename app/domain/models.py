"""The mutable game state of one university (one player).

These are plain dataclasses with no knowledge of the database or of HTTP. The
infrastructure layer converts them to/from database rows (see the repository
Adapter), and the game layer mutates them through commands.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from app.domain.enums import AiMode, DecisionStatus, EventStatus, RankId
from app.domain.errors import InsufficientResources
from app.domain.values import Cost


@dataclass(slots=True)
class Wallet:
    """Current amounts of every resource. Encapsulates the "never negative" rule."""

    budget: float = 0.0
    knowledge: float = 0.0
    reputation: float = 0.0
    students: float = 0.0

    def can_afford(self, cost: Cost) -> bool:
        # A tiny epsilon forgives floating point dust (e.g. 14.999999 vs 15).
        eps = 1e-6
        return self.budget + eps >= cost.budget and self.knowledge + eps >= cost.knowledge

    def pay(self, cost: Cost) -> None:
        if not self.can_afford(cost):
            raise InsufficientResources(
                f"Not enough resources: need €{cost.budget:,.0f} and {cost.knowledge:,.0f} KP."
            )
        # Rounded to cents / hundredths of a KP so balances never drift into dust.
        self.budget = max(0.0, round(self.budget - cost.budget, 2))
        self.knowledge = max(0.0, round(self.knowledge - cost.knowledge, 2))


@dataclass(frozen=True, slots=True)
class Modifier:
    """A temporary multiplier, usually caused by a random event.

    ``target`` is a resource ("knowledge"), ``"all"``, ``"click"``, ``"attraction"``
    or a tag such as ``"tag:lab"``.
    """

    source: str
    label: str
    target: str
    factor: float
    expires_at: float

    def is_active(self, now: float) -> bool:
        return now < self.expires_at


@dataclass(frozen=True, slots=True)
class ChoiceOption:
    """A response the player may pick for a pending event, with its price fixed at spawn time."""

    id: str
    label: str
    description: str
    cost: Cost = field(default_factory=Cost)


@dataclass(slots=True)
class EventRecord:
    """One random event that happened (or is happening) at the university."""

    id: str
    key: str
    title: str
    description: str
    icon: str
    status: EventStatus
    created_at: float
    expires_at: float | None = None
    choices: list[ChoiceOption] = field(default_factory=list)
    chosen: str | None = None
    outcome: str | None = None

    @property
    def is_pending(self) -> bool:
        return self.status is EventStatus.PENDING


@dataclass(slots=True)
class Stats:
    """Lifetime counters used by achievements and the leaderboard."""

    total_clicks: int = 0
    lifetime_budget: float = 0.0
    lifetime_knowledge: float = 0.0
    peak_students: float = 0.0
    events_resolved: int = 0
    event_counts: dict[str, int] = field(default_factory=dict)
    choice_counts: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class GameState:
    """Everything that must be persisted for one university."""

    player_id: str
    university_name: str
    wallet: Wallet
    created_at: float
    last_tick_at: float
    next_event_at: float
    rank: RankId = RankId.STUDENT_REPRESENTATIVE
    items: dict[str, int] = field(default_factory=dict)
    achievements: dict[str, float] = field(default_factory=dict)
    modifiers: list[Modifier] = field(default_factory=list)
    events: list[EventRecord] = field(default_factory=list)
    stats: Stats = field(default_factory=Stats)
    click_tokens: float = 0.0
    version: int = 0
    save_version: int = 2  # 1 = saved before the level system (see app/game/migrations.py)

    def level(self, item_id: str) -> int:
        return self.items.get(item_id, 0)

    @property
    def pending_event(self) -> EventRecord | None:
        return next((e for e in self.events if e.is_pending), None)

    def find_event(self, event_id: str) -> EventRecord | None:
        return next((e for e in self.events if e.id == event_id), None)

    def iter_history(self) -> Iterator[EventRecord]:
        """Iterate events from newest to oldest (Iterator pattern via a generator)."""
        yield from sorted(self.events, key=lambda e: e.created_at, reverse=True)

    def active_modifiers(self, now: float) -> list[Modifier]:
        return [m for m in self.modifiers if m.is_active(now)]


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    university_name: str
    rank: RankId
    students: float
    reputation: float
    lifetime_budget: float


@dataclass(slots=True)
class PlayerSettings:
    """Per-university settings that are not part of the game rules.

    ``time_offset`` implements the demo speed-up: game time = real time + offset.
    Only demo universities may run faster than real time.
    """

    player_id: str
    ai_mode: AiMode = AiMode.OFF
    speed: float = 1.0
    time_offset: float = 0.0
    last_real: float = 0.0
    is_demo: bool = False

    def game_time(self, real_now: float) -> float:
        return real_now + self.time_offset

    def fold_speed(self, real_now: float, max_gap: float = 60.0, *, paused: bool = False) -> None:
        """Account for real time that passed at ``speed`` since ``last_real``.

        ``paused``: a crisis waits for an answer, so the fast-forward stops (1x) until it
        is resolved - at 100x a 90-second decision window would last under a second.
        """
        if self.last_real and self.speed != 1.0 and not paused:
            gap = max(0.0, real_now - self.last_real)
            if self.speed > 1.0:
                gap = min(gap, max_gap)  # a long absence is not 100x fast-forwarded
            # speed 0 = demo pause: game time stands still however long it lasts.
            self.time_offset += (self.speed - 1.0) * gap
        self.last_real = real_now


@dataclass(slots=True)
class DecisionRecord:
    """One decision of the AI Rector: the Rector's Diary and the audit log."""

    id: str
    player_id: str
    game_time: float
    created_at: float
    mode: AiMode
    provider: str  # "planner", "ollama", ...
    model: str
    prompt_version: str
    observation_hash: str
    action_id: str
    action_label: str
    target: str | None
    reasoning: str
    expected_effect: str
    latency_ms: float
    status: DecisionStatus
    day: int = 1
    fallback_reason: str | None = None
    result: str | None = None
