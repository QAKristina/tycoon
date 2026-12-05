"""Request/response models of the AI Rector endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.api.schemas.game import Schema
from app.domain.enums import AiMode


class SetModeRequest(BaseModel):
    mode: AiMode


class DecisionOut(Schema):
    id: str
    day: int
    game_time: float
    created_at: float
    mode: AiMode
    provider: str
    model: str
    action_id: str
    action_label: str
    target: str | None
    reasoning: str
    expected_effect: str
    latency_ms: float
    status: str
    fallback_reason: str | None
    result: str | None


class RectorStatusOut(Schema):
    mode: AiMode
    provider: str
    model: str
    online: bool
    offline_reason: str | None
    thinking: bool
    diary: list[DecisionOut] = Field(default_factory=list)
    suggestion: DecisionOut | None = None
