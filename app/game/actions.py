"""One vocabulary of actions shared by human-facing APIs, the AI Rector and the HPC bots.

An action id is a short string such as ``build:library``, ``hire:lecturer``,
``faculty:fist``, ``research:double_espresso``, ``event:hire_it`` or ``wait``.
``legal_actions`` lists them with their price and whether they are valid *right
now*; the engine executes them through the normal commands, so an AI or a bot
can never do anything a human player could not.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import Category
from app.domain.errors import GameError
from app.domain.values import Cost

VERBS: dict[Category, str] = {
    Category.BUILDING: "build",
    Category.STAFF: "hire",
    Category.FACULTY: "faculty",
    Category.RESEARCH: "research",
}
CATEGORY_OF_VERB: dict[str, Category] = {verb: cat for cat, verb in VERBS.items()}
WAIT = "wait"
EVENT = "event"


class UnknownAction(GameError):
    """The action id is not part of the vocabulary (or does not fit the item)."""


@dataclass(frozen=True, slots=True)
class LegalAction:
    """A possible action with its price; ``valid`` says whether it can be taken now."""

    id: str
    kind: str  # build | hire | faculty | research | event | wait
    target: str | None  # item id or event choice id
    label: str
    cost: Cost
    valid: bool
    reason: str | None = None
    blocked_by_cost: bool = False  # unlocked, only too expensive right now


def action_id_for(category: Category, item_id: str) -> str:
    return f"{VERBS[category]}:{item_id}"


def parse_action(action_id: str) -> tuple[str, str | None]:
    """Split ``"build:library"`` into ``("build", "library")``; validates the verb."""
    if action_id == WAIT:
        return WAIT, None
    verb, sep, target = action_id.partition(":")
    target = target.removesuffix("@auto")  # placement is a fixed layout: @auto is implied
    if not sep or not target or (verb not in CATEGORY_OF_VERB and verb != EVENT):
        raise UnknownAction(f"Unknown action '{action_id}'.")
    return verb, target
