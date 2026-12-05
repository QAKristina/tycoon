"""FastAPI application factory.

Run locally with::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.ai.runner import RectorRunner
from app.api.routes import ai, demo, game, hpc, meta
from app.core.config import Settings, get_settings
from app.core.dependencies import build_container
from app.domain.errors import GameError

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
log = logging.getLogger("tycoon")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if not log.handlers:  # show the system check and AI decisions next to uvicorn's own log
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = build_container(settings)
        app.state.container = container
        runner = RectorRunner(container.rector) if settings.ai_background else None
        if runner:
            runner.start()
        report = demo.system_report(container)
        log.info(
            "System check: AI provider=%s, brain=%s, Ollama=%s, HPC results=%s, demo=%s",
            report["ai_provider"], report["active_brain"],
            report["ollama"].get("message", "not configured"),
            ", ".join(report["hpc_results"]) or "none", report["demo_enabled"],
        )  # fmt: skip
        yield
        if runner:
            runner.stop()
        container.db_engine.dispose()

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    @app.exception_handler(GameError)
    async def game_error_handler(_: Request, exc: GameError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/api"):
            # Revalidate the frontend on every load (ETag), so an update is never hidden
            # behind a stale cached JavaScript module.
            response.headers.setdefault("Cache-Control", "no-cache")
        if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'"
            )
        return response

    app.include_router(meta.router)
    app.include_router(game.router)
    app.include_router(ai.router)
    app.include_router(hpc.router)
    app.include_router(demo.router)
    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


app = create_app()
