"""Static game data and health check."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas.game import (
    AchievementOut,
    CatalogItemOut,
    CatalogOut,
    CostOut,
    RankInfoOut,
)
from app.core.dependencies import EngineDep
from app.game.catalog import ResearchUpgrade
from app.game.progression import all_ranks, rank_state

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "message": "The university is open. The coffee machine is warm."}


@router.get("/catalog", response_model=CatalogOut)
def catalog(engine: EngineDep) -> CatalogOut:
    """Names, descriptions and effects of everything in the game (cache this)."""
    items = [
        CatalogItemOut(
            id=item.id,
            category=item.category.value,
            name=item.name,
            description=item.description,
            icon=item.icon,
            effects=item.effect_lines(),
            base_cost=CostOut(budget=item.base_cost.budget, knowledge=item.base_cost.knowledge),
            max_level=item.max_level,
            required_rank=item.required_rank.value,
            required_rank_title=rank_state(item.required_rank).title,
            requires=item.requires,
            branch=item.branch if isinstance(item, ResearchUpgrade) else None,
        )
        for item in engine.catalog
    ]
    achievements = [
        AchievementOut(id=a.id, title=a.title, description=a.description, icon=a.icon)
        for a in engine.achievements
    ]
    ranks = [
        RankInfoOut(
            id=r.rank_id.value,
            title=r.title,
            motto=r.motto,
            students=r.requirement.students,
            reputation=r.requirement.reputation,
            production_bonus=r.production_bonus,
            click_multiplier=r.click_multiplier,
        )
        for r in all_ranks()
    ]
    return CatalogOut(items=items, achievements=achievements, ranks=ranks)
