"""Structured output the AI Rector must return (validated with Pydantic)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

MAX_REASONING = 280


class RectorDecision(BaseModel):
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
