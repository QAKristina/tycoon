"""Data contract of the AI Rector: observation v2 (what it sees) and the decision it returns.

Both are Pydantic models, so a malformed observation fails loudly in tests and a
malformed answer from a language model is rejected before it can do anything.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OBSERVATION_VERSION = 2
MAX_REASONING = 280


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Amount(_Strict):
    budget: float | None = None
    kp: float | None = None


class RankInfo(_Strict):
    current: str
    next: str | None = None
    progress_pct: int
    requirements_missing: dict[str, float] = Field(default_factory=dict)


class Resources(_Strict):
    budget: float
    kp: float
    students: float
    student_capacity: float
    reputation: float
    happiness: float


class PerSecond(_Strict):
    budget: float
    kp: float
    reputation: float
    students: float
    staff_upkeep: float


class Production(_Strict):
    budget: float | None = None
    kp: float | None = None
    reputation: float | None = None


class BuiltItem(_Strict):
    id: str
    level: int
    max_level: int | None = None
    next_milestone: int | None = None
    prod_per_s: Production | None = None
    upkeep_per_s: float | None = None
    next_level_cost: Amount | None = None


class LockedItem(_Strict):
    id: str
    unlock: str


class ActiveEvent(_Strict):
    label: str
    remaining_s: int
    effect: str


class PendingChoice(_Strict):
    title: str
    description: str


class Projection(_Strict):
    score: float | None = None
    budget: float | None = None
    kp_pct: float | None = None
    budget_pct: float | None = None
    rank_progress_pct: float | None = None


class ObservedAction(_Strict):
    id: str
    what: str
    cost: Amount | None = None
    reaches_milestone: bool | None = None
    projected_10min: Projection
    time_to_afford_s: int | None = None


class ObservationV2(_Strict):
    observation_version: Literal[2]
    balance_profile: str
    day: int
    rank: RankInfo
    resources: Resources
    per_second: PerSecond
    buildings: list[BuiltItem]
    staff: list[BuiltItem]
    faculties: list[BuiltItem]
    research_done: int
    locked: list[LockedItem]
    active_events: list[ActiveEvent]
    pending_choice: PendingChoice | None = None
    legal_actions: list[ObservedAction]


class RectorDecision(BaseModel):
    """What the Rector (planner or language model) answers. Shape unchanged since v1."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    action_id: str = Field(min_length=1, max_length=80)
    reasoning: str = Field(min_length=1, max_length=600, description="short, in character, funny")
    expected_effect: str = Field(default="", max_length=300, description="short")


# The schema sent to Ollama (structured output): only the fields we need.
DECISION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "action_id": {"type": "string"},
        "reasoning": {"type": "string"},
        "expected_effect": {"type": "string"},
    },
    "required": ["action_id", "reasoning", "expected_effect"],
}
