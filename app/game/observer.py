"""A tiny synchronous event bus (Observer pattern).

Game systems do not call each other directly. Instead, commands publish facts
("an item was purchased", "resources changed") and interested systems -
achievements, rank progression, notifications - subscribe to them. Adding a new
system therefore never requires editing the commands (Open/Closed principle).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.domain.enums import Topic
from app.game.context import GameContext


@dataclass(frozen=True, slots=True)
class DomainEvent:
    topic: Topic
    context: GameContext
    data: dict[str, Any] = field(default_factory=dict)


Subscriber = Callable[[DomainEvent], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[Topic, list[Subscriber]] = defaultdict(list)

    def subscribe(self, subscriber: Subscriber, *topics: Topic) -> None:
        for topic in topics:
            self._subscribers[topic].append(subscriber)

    def publish(self, topic: Topic, context: GameContext, **data: Any) -> None:
        event = DomainEvent(topic, context, data)
        for subscriber in list(self._subscribers[topic]):
            subscriber(event)
