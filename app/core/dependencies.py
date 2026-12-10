"""Composition root and FastAPI dependencies (Dependency Injection).

``build_container`` wires concrete implementations (SQLite, system clock, Python
random, the chosen AI provider) into the abstract game. FastAPI's ``Depends``
then hands the services to route handlers. Tests build the same graph with fakes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import Engine

from app.ai.planner import PlannerConfig, RolloutPlanner
from app.ai.providers import GuardedRector, OllamaRector, RectorProvider
from app.ai.rector import AIRector, DecisionCadence
from app.ai.service import RectorService
from app.core.config import Settings
from app.game.engine import GameEngine
from app.game.services import GameService
from app.hpc.lab import HpcLab
from app.infrastructure.database import create_db_engine, create_session_factory, init_db
from app.infrastructure.system import PythonRandom, SystemClock
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork


@dataclass(slots=True)
class Container:
    settings: Settings
    db_engine: Engine
    games: GameService
    rector: RectorService
    ollama: OllamaRector | None
    hpc: HpcLab


def build_engine(settings: Settings) -> GameEngine:
    catalog = settings.profile().catalog
    return GameEngine(catalog, settings.balance(), PythonRandom(settings.random_seed))


def build_language_model(settings: Settings) -> OllamaRector | None:
    if settings.ai_provider == "ollama":
        return OllamaRector(
            settings.ollama_url,
            settings.ollama_model,
            settings.ai_timeout,
            cpu_only=settings.ollama_device == "cpu",
            threads=settings.ollama_threads,
            gpu_layers=settings.ollama_gpu_layers,
        )
    return None


def build_container(settings: Settings) -> Container:
    db_engine = create_db_engine(settings.database_url)
    init_db(db_engine)
    session_factory = create_session_factory(db_engine)

    def uow_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    clock = SystemClock()
    engine = build_engine(settings)
    games = GameService(uow_factory=uow_factory, engine=engine, clock=clock)

    ollama = build_language_model(settings)
    primary: RectorProvider | None = ollama
    brain = GuardedRector(primary, timeout=settings.ai_timeout)
    planner = RolloutPlanner(
        # Coarse, cheap rollouts: the laptop must keep rendering the game smoothly at 100x.
        PlannerConfig(rollouts=settings.ai_rollouts, step=120, shortlist=6),
        settings.balance(),
        engine.catalog,
    )
    rector = RectorService(
        games,
        uow_factory,
        AIRector(engine, planner, brain),
        DecisionCadence(settings.ai_interval),
        clock,
        min_real_gap=settings.ai_min_gap,
    )
    return Container(settings, db_engine, games, rector, ollama, HpcLab())


def build_service(settings: Settings) -> tuple[GameService, Engine]:
    """Kept for scripts: just the game service and the database engine."""
    container = build_container(settings)
    return container.games, container.db_engine


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


def get_game_service(request: Request) -> GameService:
    return get_container(request).games


def get_game_engine(request: Request) -> GameEngine:
    return get_container(request).games.engine


def get_rector_service(request: Request) -> RectorService:
    return get_container(request).rector


ContainerDep = Annotated[Container, Depends(get_container)]
ServiceDep = Annotated[GameService, Depends(get_game_service)]
EngineDep = Annotated[GameEngine, Depends(get_game_engine)]
RectorDep = Annotated[RectorService, Depends(get_rector_service)]
PlayerIdDep = Annotated[
    str,
    Header(alias="X-Player-Id", pattern=r"^[0-9a-f]{32}$", description="Your university id."),
]
