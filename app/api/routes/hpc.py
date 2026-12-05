"""HPC Lab endpoints. Handlers only translate HTTP <-> service calls."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from app.core.dependencies import ContainerDep

router = APIRouter(prefix="/api/hpc", tags=["hpc lab"])


class MiniSimRequest(BaseModel):
    seeds: int = Field(default=50, ge=5, le=100, description="Games per strategy (4 strategies).")


@router.get("/results")
def results(container: ContainerDep) -> dict[str, Any]:
    """Committed experiment results (hardware, workers, wall time and git commit included)."""
    return container.hpc.results()


@router.post("/minisim", status_code=status.HTTP_202_ACCEPTED)
def start_minisim(body: MiniSimRequest, container: ContainerDep) -> dict[str, Any]:
    """Start a small local batch in the background (one at a time)."""
    return container.hpc.start(body.seeds)


@router.get("/minisim")
def minisim_status(container: ContainerDep) -> dict[str, Any]:
    return container.hpc.status() or {"total": 0, "done": 0, "finished": False}
