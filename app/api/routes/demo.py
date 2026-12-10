"""Forum demo mode and the system check. Handlers only translate HTTP <-> service calls."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.schemas.game import ActionOut, GameStateOut
from app.core.dependencies import Container, ContainerDep, PlayerIdDep

router = APIRouter(prefix="/api", tags=["demo"])


class SpeedRequest(BaseModel):
    speed: Literal[0, 1, 10, 100]  # 0 = pause


def _demo_on(container: Container) -> None:
    if not container.settings.demo_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demo mode is switched off.")


@router.post("/demo", response_model=GameStateOut, status_code=status.HTTP_201_CREATED)
def start_demo(container: ContainerDep) -> GameStateOut:
    """Create a fresh prepared demo university (also used by "Reset demo")."""
    _demo_on(container)
    return GameStateOut.model_validate(container.games.create_demo())


@router.put("/demo/speed")
def set_speed(
    body: SpeedRequest, player_id: PlayerIdDep, container: ContainerDep
) -> dict[str, float]:
    """Pause (0) / 1x / 10x / 100x game time - enforced on the server, demo saves only."""
    _demo_on(container)
    return {"speed": container.games.set_speed(player_id, float(body.speed)).speed}


@router.get("/demo/speed")
def get_speed(player_id: PlayerIdDep, container: ContainerDep) -> dict[str, float]:
    """Current speed (0 = paused), so a reloaded page shows the right button."""
    return {"speed": container.games.settings(player_id).speed}


@router.post("/demo/event", response_model=ActionOut)
def trigger_event(player_id: PlayerIdDep, container: ContainerDep) -> ActionOut:
    _demo_on(container)
    return ActionOut.model_validate(container.games.force_event(player_id))


@router.get("/status")
def system_status(container: ContainerDep) -> dict[str, Any]:
    """Startup check for the presenter: which AI brain, is Ollama up, which HPC results."""
    return system_report(container)


def system_report(container: Container) -> dict[str, Any]:
    settings = container.settings
    ollama: dict[str, Any] = {"configured": container.ollama is not None}
    if container.ollama is not None:
        ok, message = container.ollama.health()
        ollama |= {"reachable": ok, "message": message, "model": container.ollama.model}
    brain = container.rector.rector.brain
    return {
        "ai_provider": settings.ai_provider,
        "active_brain": f"{brain.name} ({brain.model})",
        "fallback": "rollout planner (offline, always available)",
        "ollama": ollama,
        "hpc_results": container.hpc.loaded(),
        "demo_enabled": settings.demo_enabled,
    }
