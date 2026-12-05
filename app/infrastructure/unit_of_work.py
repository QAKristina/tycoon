"""Unit of Work: one database transaction per player action (context manager)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from app.domain.errors import ConcurrencyConflict
from app.infrastructure.repositories.memory_repository import InMemoryGameRepository
from app.infrastructure.repositories.session_repository import (
    InMemorySessionRepository,
    SqlAlchemySessionRepository,
)
from app.infrastructure.repositories.sqlalchemy_repository import SqlAlchemyGameRepository


class SqlAlchemyUnitOfWork:
    """Usage::

        with SqlAlchemyUnitOfWork(session_factory) as uow:
            state = uow.games.get(player_id)
            ...
            uow.games.save(state)
            uow.commit()

    Anything not committed is rolled back when the block exits.
    """

    games: SqlAlchemyGameRepository
    sessions: SqlAlchemySessionRepository

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        self.games = SqlAlchemyGameRepository(self._session)
        self.sessions = SqlAlchemySessionRepository(self._session)
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._session is not None:
            self._session.rollback()
            self._session.close()
            self._session = None

    def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        try:
            self._session.commit()
        except StaleDataError as exc:
            self._session.rollback()
            raise ConcurrencyConflict("The game was updated elsewhere. Please refresh.") from exc

    def rollback(self) -> None:
        if self._session is not None:
            self._session.rollback()


class InMemoryUnitOfWork:
    """Test double that shares one in-memory repository across transactions."""

    def __init__(
        self,
        repository: InMemoryGameRepository | None = None,
        sessions: InMemorySessionRepository | None = None,
    ) -> None:
        self.games = repository or InMemoryGameRepository()
        self.sessions = sessions or InMemorySessionRepository()
        self.committed = 0

    def __enter__(self) -> InMemoryUnitOfWork:
        return self

    def __exit__(self, *exc_info: Any) -> None:
        return None

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        return None
