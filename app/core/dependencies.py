"""Composition root and FastAPI dependencies (Dependency Injection).

``build_service`` wires concrete implementations (SQLite, system clock, Python
random) into the abstract game. FastAPI's ``Depends`` then hands the service to
route handlers. Tests build the same graph with fakes.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import Engine

from app.core.config import Settings
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.engine import GameEngine
from app.game.services import GameService
from app.infrastructure.database import create_db_engine, create_session_factory, init_db
from app.infrastructure.system import PythonRandom, SystemClock
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork


def build_engine(settings: Settings) -> GameEngine:
    catalog = Catalog.from_specs(ALL_ITEMS)
    return GameEngine(catalog, settings.balance(), PythonRandom(settings.random_seed))


def build_service(settings: Settings) -> tuple[GameService, Engine]:
    db_engine = create_db_engine(settings.database_url)
    init_db(db_engine)
    session_factory = create_session_factory(db_engine)
    service = GameService(
        uow_factory=lambda: SqlAlchemyUnitOfWork(session_factory),
        engine=build_engine(settings),
        clock=SystemClock(),
    )
    return service, db_engine


def get_game_service(request: Request) -> GameService:
    service: GameService = request.app.state.game_service
    return service


def get_game_engine(request: Request) -> GameEngine:
    engine: GameEngine = request.app.state.game_engine
    return engine


ServiceDep = Annotated[GameService, Depends(get_game_service)]
EngineDep = Annotated[GameEngine, Depends(get_game_engine)]
PlayerIdDep = Annotated[
    str,
    Header(alias="X-Player-Id", pattern=r"^[0-9a-f]{32}$", description="Your university id."),
]
