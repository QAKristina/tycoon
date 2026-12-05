"""What the AI Rector sees: a compact JSON built from the engine (~300-500 tokens).

Only *valid* actions appear, at most ``top_n`` of them (best planner score
first), plus "wait" and every affordable answer to a pending crisis. The
``projected`` numbers come from the planner's rollouts - the language model is
never asked to do arithmetic.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from app.ai.planner import ScoredAction
from app.domain.models import GameState
from app.game.actions import EVENT, WAIT
from app.game.engine import GameEngine
from app.game.progression import rank_state

SECONDS_PER_DAY = 600.0  # one "university day" in the diary = 10 game-minutes


@dataclass(frozen=True, slots=True)
class Observation:
    payload: dict[str, Any]
    ranked: list[ScoredAction]
    day: int
    legal_ids: frozenset[str] = field(default_factory=frozenset)

    @property
    def text(self) -> str:
        return json.dumps(self.payload, separators=(",", ":"), ensure_ascii=False)

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]

    def scored(self, action_id: str) -> ScoredAction | None:
        return next((s for s in self.ranked if s.action.id == action_id), None)


def university_day(state: GameState, now: float) -> int:
    return 1 + int(max(0.0, now - state.created_at) // SECONDS_PER_DAY)


def _round(value: float) -> float | int:
    return round(value) if abs(value) >= 10 else round(value, 1)


def build_observation(
    engine: GameEngine,
    state: GameState,
    now: float,
    ranked: list[ScoredAction],
    top_n: int = 6,
) -> Observation:
    report = engine.calculator.report(state, now)
    rank = rank_state(state.rank)
    nxt = rank.next_rank()
    w = state.wallet

    must_show = [s for s in ranked if s.action.kind in (EVENT, WAIT)]
    best = [s for s in ranked if s.action.kind not in (EVENT, WAIT)][:top_n]
    shown = sorted(best + must_show, key=lambda s: s.score, reverse=True)

    actions = []
    for s in shown:
        entry: dict[str, Any] = {"id": s.action.id, "what": s.action.label}
        cost = {}
        if s.action.cost.budget:
            cost["budget"] = _round(s.action.cost.budget)
        if s.action.cost.knowledge:
            cost["kp"] = _round(s.action.cost.knowledge)
        if cost:
            entry["cost"] = cost
        projected = {
            "score": round(s.score, 2),
            "budget_10min": _round(s.budget_delta),
            "kp_rate_pct": round(s.knowledge_rate_pct),
            "budget_rate_pct": round(s.budget_rate_pct),
            "rank_progress_pct": round(s.rank_progress_delta * 100),
        }
        entry["projected"] = {k: v for k, v in projected.items() if v}
        actions.append(entry)

    pending = state.pending_event
    payload: dict[str, Any] = {
        "day": university_day(state, now),
        "rank": rank.title,
        "next_rank": None
        if nxt is None
        else {
            "title": nxt.title,
            "needs_students": nxt.requirement.students,
            "needs_reputation": nxt.requirement.reputation,
            "progress_pct": round(rank.progress_to_next(state) * 100),
        },
        "resources": {
            "budget": _round(w.budget),
            "kp": _round(w.knowledge),
            "students": _round(w.students),
            "seats": _round(report.capacity),
            "reputation": _round(w.reputation),
        },
        "per_second": {
            "budget": _round(report.total.budget),
            "kp": _round(report.total.knowledge),
            "reputation": _round(report.total.reputation),
        },
        "active_events": [
            {"label": m.label, "remaining_s": round(m.expires_at - now)}
            for m in state.active_modifiers(now)
        ],
        "pending_choice": None
        if pending is None
        else {"title": pending.title, "description": pending.description},
        "legal_actions": actions,
    }
    return Observation(
        payload=payload,
        ranked=shown,
        day=payload["day"],
        legal_ids=frozenset(s.action.id for s in shown),
    )
