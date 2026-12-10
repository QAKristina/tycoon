"""AI Rector endpoints. Handlers only translate HTTP <-> service calls."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status

from app.api.schemas.ai import RectorStatusOut, SetModeRequest
from app.api.schemas.game import ActionOut
from app.core.dependencies import PlayerIdDep, RectorDep

router = APIRouter(prefix="/api/ai", tags=["ai rector"])


@router.get("", response_model=RectorStatusOut)
def rector_status(player_id: PlayerIdDep, rector: RectorDep) -> RectorStatusOut:
    """Mode, active brain (planner / Ollama / offline fallback) and the Rector's Diary."""
    return RectorStatusOut.model_validate(rector.status(player_id))


@router.get("/last")
def last_decision(player_id: PlayerIdDep, rector: RectorDep) -> dict[str, Any]:
    """The observation the Rector saw for its latest decision and what it answered."""
    return rector.last_turn(player_id) or {}


@router.put("/mode", response_model=RectorStatusOut)
def set_mode(body: SetModeRequest, player_id: PlayerIdDep, rector: RectorDep) -> RectorStatusOut:
    """off / advisor (the AI suggests) / autopilot (the AI acts)."""
    return RectorStatusOut.model_validate(rector.set_mode(player_id, body.mode))


@router.post("/decide", status_code=status.HTTP_202_ACCEPTED)
def decide_now(player_id: PlayerIdDep, rector: RectorDep) -> dict[str, str]:
    """Ask for a decision on the next tick. The answer appears in the diary."""
    rector.request_decision(player_id)
    return {"status": "thinking"}


@router.post("/suggestions/{decision_id}/accept", response_model=ActionOut)
def accept(decision_id: str, player_id: PlayerIdDep, rector: RectorDep) -> ActionOut:
    """Advisor mode: the human approves the AI's suggestion; the engine executes it."""
    return ActionOut.model_validate(rector.accept(player_id, decision_id))


@router.post("/suggestions/{decision_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss(decision_id: str, player_id: PlayerIdDep, rector: RectorDep) -> None:
    rector.dismiss(player_id, decision_id)
