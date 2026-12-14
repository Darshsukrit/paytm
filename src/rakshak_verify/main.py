"""FastAPI application factory — wires routes, middleware, and lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from rakshak_verify.api.routes.auth import router as auth_router
from rakshak_verify.api.routes.health import router as health_router
from rakshak_verify.api.routes.notifications import router as notifications_router
from rakshak_verify.api.routes.verify import router as verify_router
from rakshak_verify.api.routes.resolve import router as resolve_router
from rakshak_verify.api.routes.shield import router as shield_router
from rakshak_verify.api.routes.websocket import router as websocket_router
from rakshak_verify.api.schemas.error import problem
from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.infrastructure.di import create_container

_settings: Settings | None = None


def _get_settings() -> Settings:
    if _settings is None:
        raise RuntimeError("Settings not initialized")
    return _settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — initialize container on startup, cleanup on shutdown."""
    global _settings
    _settings = Settings()
    container = create_container(_settings)
    await container.initialize()
    app.state.container = container
    yield
    await container.shutdown()


app = FastAPI(
    title="Paytm Rakshak Verify",
    description="Cryptographically certain payment verification backend",
    version="0.1.0",
    lifespan=lifespan,
)

# Include routes
app.include_router(auth_router)
app.include_router(verify_router)
app.include_router(notifications_router)
app.include_router(shield_router)
app.include_router(resolve_router)
app.include_router(websocket_router)
app.include_router(health_router)


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> Response:
    return JSONResponse(
        status_code=404,
        content=problem(
            status_code=404,
            title="Not found",
            detail="The requested resource was not found",
            instance=request.url.path,
        ).model_dump(),
    )


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception) -> Response:
    return JSONResponse(
        status_code=500,
        content=problem(
            status_code=500,
            title="Internal server error",
            detail="An unexpected error occurred",
            instance=request.url.path,
        ).model_dump(),
    )
