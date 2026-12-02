"""Game endpoints. Handlers only translate HTTP <-> service calls."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.schemas.game import (
    ActionOut,
    ClickRequest,
    CreatePlayerRequest,
    GameStateOut,
    LeaderboardEntryOut,
    PurchaseRequestBody,
    ResolveEventRequest,
)
from app.core.dependencies import PlayerIdDep, ServiceDep

router = APIRouter(prefix="/api", tags=["game"])


@router.post("/players", response_model=GameStateOut, status_code=status.HTTP_201_CREATED)
def create_player(body: CreatePlayerRequest, service: ServiceDep) -> GameStateOut:
    """Found a new university. Returns its id, which the browser keeps."""
    return GameStateOut.model_validate(service.create_player(body.university_name.strip()))


@router.get("/game", response_model=GameStateOut)
def get_game(player_id: PlayerIdDep, service: ServiceDep) -> GameStateOut:
    """Current state, with production since the last request calculated server-side."""
    return GameStateOut.model_validate(service.get_state(player_id))


@router.post("/game/click", response_model=ActionOut)
def click(body: ClickRequest, player_id: PlayerIdDep, service: ServiceDep) -> ActionOut:
    """Approve another administrative document (or a small batch of them)."""
    return ActionOut.model_validate(service.click(player_id, body.count))


@router.post("/game/purchase", response_model=ActionOut)
def purchase(body: PurchaseRequestBody, player_id: PlayerIdDep, service: ServiceDep) -> ActionOut:
    return ActionOut.model_validate(
        service.purchase(player_id, body.item_id, body.quantity, body.request_id)
    )


@router.post("/game/events/{event_id}/resolve", response_model=ActionOut)
def resolve_event(
    event_id: str, body: ResolveEventRequest, player_id: PlayerIdDep, service: ServiceDep
) -> ActionOut:
    return ActionOut.model_validate(
        service.resolve_event(player_id, event_id, body.choice_id, body.request_id)
    )


@router.get("/leaderboard", response_model=list[LeaderboardEntryOut])
def leaderboard(service: ServiceDep) -> list[LeaderboardEntryOut]:
    return [LeaderboardEntryOut.model_validate(e) for e in service.leaderboard(10)]
