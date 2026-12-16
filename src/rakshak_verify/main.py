"""FastAPI application factory — wires routes, middleware, and lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from rakshak_verify.api.middleware.body_limit import RequestBodyLimit
from rakshak_verify.api.routes.auth import router as auth_router
from rakshak_verify.api.routes.cases import router as cases_router
from rakshak_verify.api.routes.health import router as health_router
from rakshak_verify.api.routes.notifications import router as notifications_router
from rakshak_verify.api.routes.resolve import router as resolve_router
from rakshak_verify.api.routes.shield import router as shield_router
from rakshak_verify.api.routes.verify import router as verify_router
from rakshak_verify.api.routes.webhooks import router as webhooks_router
from rakshak_verify.api.routes.websocket import router as websocket_router
from rakshak_verify.api.schemas.error import problem
from rakshak_verify.application.services.case_service import CaseNotFound, InvalidEvidence
from rakshak_verify.application.services.protection_errors import WorkflowError
from rakshak_verify.domain.exceptions import DuplicateRequest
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

app.add_middleware(RequestBodyLimit)

# Include routes
app.include_router(auth_router)
app.include_router(cases_router)
app.include_router(webhooks_router)
app.include_router(verify_router)
app.include_router(notifications_router)
app.include_router(shield_router)
app.include_router(shield_router, prefix="/api/v1")
app.include_router(resolve_router)
app.include_router(resolve_router, prefix="/api/v1")
app.include_router(websocket_router)
app.include_router(health_router)


@app.exception_handler(CaseNotFound)
async def case_not_found(request: Request, exc: Exception) -> Response:
    return JSONResponse(status_code=404, content={"detail": "Case or evidence not found"})


@app.exception_handler(DuplicateRequest)
async def idempotency_conflict(request: Request, exc: Exception) -> Response:
    return JSONResponse(status_code=409, content={"detail": "Idempotency key conflict"})


@app.exception_handler(InvalidEvidence)
async def invalid_evidence(request: Request, exc: Exception) -> Response:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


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


@app.exception_handler(WorkflowError)
async def workflow_error(request: Request, exc: WorkflowError) -> Response:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
