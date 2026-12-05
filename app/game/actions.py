"""One vocabulary of level-based actions for the API, the AI Rector and the HPC bots.

* ``unlock:<id>`` - build a building / open a faculty / fund research (level 0 -> 1)
* ``hire:<staff_id>`` - hire a staff role (level 0 -> 1)
* ``upgrade:<id>:+<n>`` - raise a built item by ``n`` levels (+1, +10 or exactly to
  the next x2 milestone)
* ``resolve_event:<event_id>:<choice_id>`` - answer a pending crisis
* ``wait``

There are no placement fields: every building has a fixed lot on the campus.
``GameEngine.legal_actions`` lists the actions with their exact (bulk) price, and
``GameEngine.apply`` runs them through the normal commands and validation chain -
an AI or a bot can never do anything a human player could not.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import Category
from app.domain.errors import GameError
from app.domain.values import Cost

UNLOCK = "unlock"
HIRE = "hire"
UPGRADE = "upgrade"
EVENT = "resolve_event"
WAIT = "wait"
PURCHASE_KINDS: tuple[str, ...] = (UNLOCK, HIRE, UPGRADE)
MAX_LEVELS_PER_ACTION = 100


class UnknownAction(GameError):
    """The action id is not part of the vocabulary (or does not fit the item)."""


@dataclass(frozen=True, slots=True)
class LegalAction:
    """A possible action with its exact price; ``valid`` says whether it can be taken now."""

    id: str
    kind: str  # unlock | hire | upgrade | resolve_event | wait
    target: str | None  # item id or event choice id
    label: str
    cost: Cost
    valid: bool
    reason: str | None = None
    blocked_by_cost: bool = False  # unlocked, only too expensive right now
    levels: int = 0  # levels added by this action
    level_after: int = 0
    reaches_milestone: bool = False
    category: str | None = None  # building | staff | faculty | research


@dataclass(frozen=True, slots=True)
class ParsedAction:
    verb: str
    target: str | None = None  # item id, or choice id for events
    levels: int = 0
    event_id: str | None = None


def first_level_action(category: Category, item_id: str) -> str:
    return f"{HIRE if category is Category.STAFF else UNLOCK}:{item_id}"


def upgrade_action(item_id: str, levels: int) -> str:
    return f"{UPGRADE}:{item_id}:+{levels}"


def event_action(event_id: str, choice_id: str) -> str:
    return f"{EVENT}:{event_id}:{choice_id}"


def parse_action(action_id: str) -> ParsedAction:
    """Validate the syntax of an action id (the engine validates the meaning)."""
    if action_id == WAIT:
        return ParsedAction(WAIT)
    parts = action_id.split(":")
    verb = parts[0]
    if verb in (UNLOCK, HIRE) and len(parts) == 2 and parts[1]:
        return ParsedAction(verb, parts[1], 1)
    if verb == UPGRADE and len(parts) == 3 and parts[1] and parts[2].startswith("+"):
        amount = parts[2][1:]
        if amount.isdigit() and 1 <= int(amount) <= MAX_LEVELS_PER_ACTION:
            return ParsedAction(verb, parts[1], int(amount))
    if verb == EVENT and len(parts) == 3 and parts[1] and parts[2]:
        return ParsedAction(verb, parts[2], 0, parts[1])
    raise UnknownAction(f"Unknown action '{action_id[:60]}'.")
