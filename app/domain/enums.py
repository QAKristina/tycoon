"""Enumerations shared by every layer of the game."""

from enum import StrEnum


class Category(StrEnum):
    """Kinds of things the player can buy."""

    BUILDING = "building"
    STAFF = "staff"
    FACULTY = "faculty"
    RESEARCH = "research"


class RankId(StrEnum):
    """Career ladder of the player, from lowest to highest."""

    STUDENT_REPRESENTATIVE = "student_representative"
    DEPARTMENT_COORDINATOR = "department_coordinator"
    DEAN = "dean"
    VICE_RECTOR = "vice_rector"
    RECTOR = "rector"
    UNIVERSITY_EMPEROR = "university_emperor"

    @property
    def order(self) -> int:
        return _RANK_ORDER[self]


_RANK_ORDER: dict[RankId, int] = {rank: i for i, rank in enumerate(RankId)}


class EventStatus(StrEnum):
    """Lifecycle of a random university event."""

    INSTANT = "instant"  # happened, consequences applied, nothing to decide
    PENDING = "pending"  # waiting for the player to pick a response
    RESOLVED = "resolved"  # the player picked a response
    EXPIRED = "expired"  # the player ignored it, the default response was applied


class Topic(StrEnum):
    """Topics published on the in-game event bus (Observer pattern)."""

    CLICKED = "clicked"
    RESOURCES_CHANGED = "resources_changed"
    ITEM_PURCHASED = "item_purchased"
    RANK_CHANGED = "rank_changed"
    EVENT_STARTED = "event_started"
    EVENT_RESOLVED = "event_resolved"
    ACHIEVEMENT_UNLOCKED = "achievement_unlocked"


class AiMode(StrEnum):
    """Who runs the university: the human, the AI as an advisor, or the AI on autopilot."""

    OFF = "off"
    ADVISOR = "advisor"  # the AI suggests, the human clicks "accept"
    AUTOPILOT = "autopilot"  # the AI acts by itself


class DecisionStatus(StrEnum):
    SUGGESTED = "suggested"  # advisor mode, waiting for the human
    APPLIED = "applied"  # executed by the engine
    ACCEPTED = "accepted"  # suggested, then accepted by the human and executed
    DISMISSED = "dismissed"  # suggested, the human said no (or it went stale)
    FAILED = "failed"  # the engine refused the action (e.g. prices changed)
    SAVING = "saving"  # the Rector chose to save up for something not affordable yet
