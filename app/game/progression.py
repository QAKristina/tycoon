"""University career progression (State pattern).

Each rank is a state object. Rank-dependent behaviour - production bonus, click
multiplier, how chaotic the university is (event frequency) and the rule for the
next promotion - lives in the state classes, not in ``if rank == ...`` chains.
The ``ProgressionTracker`` (an Observer) moves the player to the next state when
the next state's entry requirement is met.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from app.domain.enums import RankId, Topic
from app.domain.models import GameState
from app.game.observer import DomainEvent, EventBus


@dataclass(frozen=True, slots=True)
class Requirement:
    """What it takes to *enter* a rank."""

    students: float = 0.0
    reputation: float = 0.0

    def is_met(self, state: GameState) -> bool:
        w = state.wallet
        return w.students >= self.students and w.reputation >= self.reputation

    def progress(self, state: GameState) -> float:
        """0..1, limited by the weakest of the two requirements."""
        parts = []
        if self.students:
            parts.append(state.wallet.students / self.students)
        if self.reputation:
            parts.append(state.wallet.reputation / self.reputation)
        return max(0.0, min(1.0, *parts)) if parts else 1.0


class RankState(ABC):
    rank_id: ClassVar[RankId]
    title: ClassVar[str]
    motto: ClassVar[str]
    requirement: ClassVar[Requirement]
    production_bonus: ClassVar[float] = 0.0  # +X to "all" production
    click_multiplier: ClassVar[float] = 1.0
    event_frequency: ClassVar[float] = 1.0  # >1 means events happen more often

    @abstractmethod
    def next_rank(self) -> RankState | None:
        """The state reached after the next promotion (None at the top)."""

    def can_promote(self, state: GameState) -> bool:
        nxt = self.next_rank()
        return nxt is not None and nxt.requirement.is_met(state)

    def progress_to_next(self, state: GameState) -> float:
        nxt = self.next_rank()
        return 1.0 if nxt is None else nxt.requirement.progress(state)

    @property
    def index(self) -> int:
        return self.rank_id.order


class StudentRepresentative(RankState):
    rank_id = RankId.STUDENT_REPRESENTATIVE
    title = "Student Representative"
    motto = "You have one student, one classroom and one very big dream."
    requirement = Requirement()

    def next_rank(self) -> RankState:
        return DepartmentCoordinator()


class DepartmentCoordinator(RankState):
    rank_id = RankId.DEPARTMENT_COORDINATOR
    title = "Department Coordinator"
    motto = "You now own a lanyard. People nod at you in corridors."
    requirement = Requirement(students=25, reputation=3)
    production_bonus = 0.05
    click_multiplier = 1.5

    def next_rank(self) -> RankState:
        return Dean()


class Dean(RankState):
    rank_id = RankId.DEAN
    title = "Dean"
    motto = "Your signature is now required on documents you will never read."
    requirement = Requirement(students=200, reputation=60)
    production_bonus = 0.10
    click_multiplier = 2.0
    event_frequency = 1.1

    def next_rank(self) -> RankState:
        return ViceRector()


class ViceRector(RankState):
    rank_id = RankId.VICE_RECTOR
    title = "Vice-Rector"
    motto = "You have a parking spot with your name on it. Someone is parked in it."
    requirement = Requirement(students=1_500, reputation=5_000)
    production_bonus = 0.20
    click_multiplier = 3.0
    event_frequency = 1.2

    def next_rank(self) -> RankState:
        return Rector()


class Rector(RankState):
    rank_id = RankId.RECTOR
    title = "Rector"
    motto = "The dream is real. The coffee machine bows when you walk by."
    requirement = Requirement(students=8_000, reputation=200_000)
    production_bonus = 0.35
    click_multiplier = 5.0
    event_frequency = 1.3

    def next_rank(self) -> RankState:
        return UniversityEmperor()


class UniversityEmperor(RankState):
    rank_id = RankId.UNIVERSITY_EMPEROR
    title = "University Emperor"
    motto = "One student became an empire. Lectures now start when YOU arrive."
    requirement = Requirement(students=40_000, reputation=5_000_000)
    production_bonus = 0.60
    click_multiplier = 10.0
    event_frequency = 1.5

    def next_rank(self) -> None:
        return None


_RANKS: dict[RankId, RankState] = {
    cls.rank_id: cls()
    for cls in (
        StudentRepresentative,
        DepartmentCoordinator,
        Dean,
        ViceRector,
        Rector,
        UniversityEmperor,
    )
}


def rank_state(rank_id: RankId) -> RankState:
    return _RANKS[rank_id]


def all_ranks() -> list[RankState]:
    return sorted(_RANKS.values(), key=lambda r: r.index)


class ProgressionTracker:
    """Observer that promotes the player whenever the state changes."""

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        bus.subscribe(self.on_change, Topic.RESOURCES_CHANGED, Topic.ITEM_PURCHASED)

    def on_change(self, event: DomainEvent) -> None:
        ctx = event.context
        current = rank_state(ctx.state.rank)
        while current.can_promote(ctx.state):
            nxt = current.next_rank()
            if nxt is None:  # pragma: no cover - can_promote already guarantees this
                break
            ctx.state.rank = nxt.rank_id
            ctx.notify("rank", f"Promoted to {nxt.title}!", nxt.motto, "🎉")
            self._bus.publish(Topic.RANK_CHANGED, ctx, rank=nxt.rank_id)
            current = nxt
