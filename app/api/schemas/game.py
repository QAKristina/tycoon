"""Pydantic request/response models.

Requests carry only *intent* ("buy 1 library"), never amounts of money or
production - the server computes all of that.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- requests


class CreatePlayerRequest(BaseModel):
    university_name: str = Field(
        default="University of Donja Gorica (Fan Edition)",
        min_length=3,
        max_length=60,
        pattern=r"^[\w .,'&()\-]+$",
    )


class ClickRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=200, description="Clicks batched by the browser.")


class PurchaseRequestBody(BaseModel):
    item_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")
    quantity: int | Literal["max", "milestone"] = Field(
        default=1, description="Levels to add: 1-100, 'milestone' (to the next x2) or 'max'."
    )
    request_id: str | None = Field(default=None, min_length=8, max_length=64)


class ResolveEventRequest(BaseModel):
    choice_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")
    request_id: str | None = Field(default=None, min_length=8, max_length=64)


# --------------------------------------------------------------------------- responses


class CostOut(Schema):
    budget: float
    knowledge: float


class RatesOut(Schema):
    budget: float
    knowledge: float
    reputation: float
    attraction: float


class ResourcesOut(Schema):
    budget: float
    knowledge: float
    reputation: float
    students: float


class ItemStateOut(Schema):
    id: str
    category: str
    level: int
    max_level: int | None
    next_cost: CostOut
    max_affordable: int
    affordable: bool
    unlocked: bool
    locked_reason: str | None
    production: RatesOut
    next_milestone: int | None
    milestone_cost: CostOut | None = None
    ten_cost: CostOut | None = None
    upkeep: float = 0.0


class RankOut(Schema):
    id: str
    title: str
    motto: str
    index: int
    total: int
    next_title: str | None
    next_students: float | None
    next_reputation: float | None
    progress: float


class ChoiceOut(Schema):
    id: str
    label: str
    description: str
    cost: CostOut


class EventOut(Schema):
    id: str
    key: str
    title: str
    description: str
    icon: str
    status: str
    created_at: float
    expires_at: float | None
    choices: list[ChoiceOut]
    chosen: str | None
    outcome: str | None


class ModifierOut(Schema):
    label: str
    target: str
    factor: float
    remaining: float


class BranchOut(Schema):
    name: str
    completed: int
    total: int


class StatsOut(Schema):
    total_clicks: int
    lifetime_budget: float
    lifetime_knowledge: float
    peak_students: float
    events_resolved: int


class NotificationOut(Schema):
    kind: str
    title: str
    message: str
    icon: str


class GameStateOut(Schema):
    player_id: str
    university_name: str
    server_time: float
    resources: ResourcesOut
    rates: RatesOut
    click_value: float
    capacity: float
    happiness: float = 1.0
    upkeep: float = 0.0
    balance_profile: str = "balance_v1"
    rank: RankOut
    items: list[ItemStateOut]
    pending_event: EventOut | None
    next_event_in: float
    events: list[EventOut]
    achievements: dict[str, float]
    modifiers: list[ModifierOut]
    research_branches: list[BranchOut]
    stats: StatsOut
    notifications: list[NotificationOut]


class ActionOut(Schema):
    message: str
    data: dict[str, float | int | str]
    state: GameStateOut


# --------------------------------------------------------------------------- static data


class CatalogItemOut(BaseModel):
    id: str
    category: str
    name: str
    description: str
    icon: str
    effects: list[str]
    base_cost: CostOut
    max_level: int | None
    required_rank: str
    required_rank_title: str
    requires: str | None
    branch: str | None


class AchievementOut(BaseModel):
    id: str
    title: str
    description: str
    icon: str


class RankInfoOut(BaseModel):
    id: str
    title: str
    motto: str
    students: float
    reputation: float
    production_bonus: float
    click_multiplier: float


class CatalogOut(BaseModel):
    items: list[CatalogItemOut]
    achievements: list[AchievementOut]
    ranks: list[RankInfoOut]


class LeaderboardEntryOut(Schema):
    university_name: str
    rank: str
    students: float
    reputation: float
    lifetime_budget: float
