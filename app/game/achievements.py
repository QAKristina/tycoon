"""Achievements.

New achievements are declared with the ``@ACHIEVEMENTS.register(...)`` decorator
on a small predicate function. ``AchievementTracker`` observes the event bus and
unlocks achievements as soon as their condition becomes true. Each unlocked
achievement also gives +1% to all production (see ``Balance.achievement_bonus``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from app.domain.enums import RankId, Topic
from app.domain.models import GameState
from app.game.catalog_data import FACULTIES, RESEARCH, STAFF
from app.game.observer import DomainEvent, EventBus

Condition = Callable[[GameState], bool]


@dataclass(frozen=True, slots=True)
class Achievement:
    id: str
    title: str
    description: str
    icon: str
    condition: Condition


class AchievementRegistry:
    def __init__(self) -> None:
        self._achievements: dict[str, Achievement] = {}

    def register(
        self, achievement_id: str, title: str, description: str, icon: str
    ) -> Callable[[Condition], Condition]:
        def decorator(condition: Condition) -> Condition:
            if achievement_id in self._achievements:
                raise ValueError(f"Duplicate achievement: {achievement_id}")
            self._achievements[achievement_id] = Achievement(
                achievement_id, title, description, icon, condition
            )
            return condition

        return decorator

    def __iter__(self) -> Iterator[Achievement]:
        return iter(self._achievements.values())

    def __len__(self) -> int:
        return len(self._achievements)

    def newly_unlocked(self, state: GameState) -> Iterator[Achievement]:
        """Generator yielding achievements whose condition just became true."""
        for achievement in self:
            if achievement.id not in state.achievements and achievement.condition(state):
                yield achievement


ACHIEVEMENTS = AchievementRegistry()
_STAFF_IDS = [s["id"] for s in STAFF]
_FACULTY_IDS = [f["id"] for f in FACULTIES]
_RESEARCH_IDS = [r["id"] for r in RESEARCH]


def _rank_at_least(state: GameState, rank: RankId) -> bool:
    return state.rank.order >= rank.order


@ACHIEVEMENTS.register("first_student", "First Student", "Your first new student enrolled.", "🎒")
def _first_student(s: GameState) -> bool:
    return s.stats.peak_students >= 2


@ACHIEVEMENTS.register(
    "first_classroom", "First Classroom", "Build your first new classroom.", "🏫"
)
def _first_classroom(s: GameState) -> bool:
    return s.level("small_classroom") >= 2


@ACHIEVEMENTS.register(
    "paper_pusher", "Efficient Office", "Approve 100 administrative documents.", "📄"
)
def _paper_pusher(s: GameState) -> bool:
    return s.stats.total_clicks >= 100


@ACHIEVEMENTS.register(
    "administrative_genius", "Administrative Genius", "Approve 1,000 documents.", "🧠"
)
def _administrative_genius(s: GameState) -> bool:
    return s.stats.total_clicks >= 1_000


@ACHIEVEMENTS.register(
    "carpal_tunnel",
    "Document Champion",
    "Approve 10,000 documents. Time for a stretch break.",
    "🦴",
)
def _carpal_tunnel(s: GameState) -> bool:
    return s.stats.total_clicks >= 10_000


@ACHIEVEMENTS.register("coffee_dependency", "Coffee Dependency", "Own 10 coffee machines.", "☕")
def _coffee_dependency(s: GameState) -> bool:
    return s.level("coffee_machine") >= 10


@ACHIEVEMENTS.register("we_are_hiring", "We're Hiring!", "Employ 10 staff members in total.", "🤝")
def _we_are_hiring(s: GameState) -> bool:
    return sum(s.level(i) for i in _STAFF_IDS) >= 10


@ACHIEVEMENTS.register("first_faculty", "First Faculty", "Open your first faculty.", "🏛️")
def _first_faculty(s: GameState) -> bool:
    return any(s.level(i) > 0 for i in _FACULTY_IDS)


@ACHIEVEMENTS.register("faculty_collector", "Faculty Collector", "Open all five faculties.", "🗂️")
def _faculty_collector(s: GameState) -> bool:
    return all(s.level(i) > 0 for i in _FACULTY_IDS)


@ACHIEVEMENTS.register("hundred_club", "The Hundred Club", "Have 100 students at once.", "💯")
def _hundred_club(s: GameState) -> bool:
    return s.wallet.students >= 100


@ACHIEVEMENTS.register("small_town", "Basically a Small Town", "Have 2,500 students.", "🏘️")
def _small_town(s: GameState) -> bool:
    return s.wallet.students >= 2_500


@ACHIEVEMENTS.register(
    "ai_teaching", "AI Is Teaching Everyone", "Hire an AI Professor, with human oversight.", "🦾"
)
def _ai_teaching(s: GameState) -> bool:
    return s.level("ai_professor") >= 1


@ACHIEVEMENTS.register(
    "too_many_meetings",
    "Well Coordinated",
    "Research 'Shared Planning Calendar' or appoint 10 Vice-Deans.",
    "📅",
)
def _too_many_meetings(s: GameState) -> bool:
    return s.level("meeting_about_meetings") > 0 or s.level("vice_dean") >= 10


@ACHIEVEMENTS.register("millionaire", "Millionaire University", "Earn €1,000,000 in total.", "💰")
def _millionaire(s: GameState) -> bool:
    return s.stats.lifetime_budget >= 1_000_000


@ACHIEVEMENTS.register(
    "big_brain", "Big Brain Energy", "Produce 100,000 Knowledge Points in total.", "🧪"
)
def _big_brain(s: GameState) -> bool:
    return s.stats.lifetime_knowledge >= 100_000


@ACHIEVEMENTS.register(
    "eternal_exam", "Flexible Schedule", "Have an exam rescheduled three times.", "⏳"
)
def _eternal_exam(s: GameState) -> bool:
    return s.stats.event_counts.get("exam_postponed", 0) >= 3


@ACHIEVEMENTS.register(
    "crisis_manager", "Crisis Manager", "Personally respond to 10 university crises.", "🧯"
)
def _crisis_manager(s: GameState) -> bool:
    return s.stats.events_resolved >= 10


@ACHIEVEMENTS.register(
    "pizza_diplomacy",
    "Student Council Partner",
    "Agree on a fair deal with the student council.",
    "🤝",
)
def _pizza_diplomacy(s: GameState) -> bool:
    counts = s.stats.choice_counts  # "pizza" was this answer's id in older saves
    return counts.get("student_protest:council", 0) + counts.get("student_protest:pizza", 0) >= 1


@ACHIEVEMENTS.register("peer_reviewed", "Peer Reviewed", "Complete every research upgrade.", "📜")
def _peer_reviewed(s: GameState) -> bool:
    return all(s.level(i) > 0 for i in _RESEARCH_IDS)


@ACHIEVEMENTS.register("deans_list", "Dean's List", "Get promoted to Dean.", "🎓")
def _deans_list(s: GameState) -> bool:
    return _rank_at_least(s, RankId.DEAN)


@ACHIEVEMENTS.register("rector_simulator_2026", "Rector Simulator 2026", "Become the Rector.", "👑")
def _rector_simulator(s: GameState) -> bool:
    return _rank_at_least(s, RankId.RECTOR)


@ACHIEVEMENTS.register(
    "long_live_the_emperor", "Long Live the Emperor", "Become the University Emperor.", "🌟"
)
def _emperor(s: GameState) -> bool:
    return _rank_at_least(s, RankId.UNIVERSITY_EMPEROR)


class AchievementTracker:
    """Observer that unlocks achievements whenever something relevant happens."""

    TOPICS = (
        Topic.CLICKED,
        Topic.RESOURCES_CHANGED,
        Topic.ITEM_PURCHASED,
        Topic.RANK_CHANGED,
        Topic.EVENT_STARTED,
        Topic.EVENT_RESOLVED,
    )

    def __init__(self, bus: EventBus, registry: AchievementRegistry = ACHIEVEMENTS) -> None:
        self._bus = bus
        self._registry = registry
        bus.subscribe(self.on_change, *self.TOPICS)

    def on_change(self, event: DomainEvent) -> None:
        ctx = event.context
        for achievement in list(self._registry.newly_unlocked(ctx.state)):
            ctx.state.achievements[achievement.id] = ctx.now
            ctx.notify(
                "achievement",
                f"Achievement unlocked: {achievement.title}",
                achievement.description,
                achievement.icon,
            )
            self._bus.publish(Topic.ACHIEVEMENT_UNLOCKED, ctx, achievement=achievement.id)
