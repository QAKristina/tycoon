"""Per-request context passed to commands, observers and event handlers."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.models import GameState


@dataclass(frozen=True, slots=True)
class Notification:
    """Something the player should see as a toast (achievement, promotion, event...)."""

    kind: str
    title: str
    message: str
    icon: str = "📣"


@dataclass(slots=True)
class GameContext:
    """The state being mutated plus the "current time" for this request."""

    state: GameState
    now: float
    notifications: list[Notification] = field(default_factory=list)

    def notify(self, kind: str, title: str, message: str, icon: str = "📣") -> None:
        self.notifications.append(Notification(kind, title, message, icon))
