"""Save migrations (pure functions on ``GameState``).

v1 -> v2: the "x23" count of a building or staff role becomes "level 23". The data
is identical (it was always stored as an integer level), so items, resources,
ranks and unlocks are kept 1:1. To be safe, offline time *before* the migration
is not paid out under the new economy (``last_tick_at`` moves to now), so a
migration can never create resources. Running it twice changes nothing.
"""

from __future__ import annotations

from app.domain.models import GameState
from app.game.context import Notification

CURRENT_SAVE_VERSION = 2


def migrate(state: GameState, now: float) -> list[Notification]:
    notes: list[Notification] = []
    if state.save_version < 2:
        state.last_tick_at = max(state.last_tick_at, now)
        state.next_event_at = max(state.next_event_at, now + 30)
        state.save_version = 2
        notes.append(
            Notification(
                "info",
                "Your university was upgraded",
                "Buildings and staff now have levels (your x23 is now Lvl 23). "
                "Everything you owned is still yours.",
                "🆙",
            )
        )
    return notes
