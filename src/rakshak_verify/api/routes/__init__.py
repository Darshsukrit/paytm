"""API routes package."""

from rakshak_verify.api.routes.auth import router as auth_router
from rakshak_verify.api.routes.health import router as health_router
from rakshak_verify.api.routes.notifications import router as notifications_router
from rakshak_verify.api.routes.resolve import router as resolve_router
from rakshak_verify.api.routes.shield import router as shield_router
from rakshak_verify.api.routes.verify import router as verify_router
from rakshak_verify.api.routes.websocket import router as websocket_router

__all__ = [
    "auth_router",
    "health_router",
    "notifications_router",
    "resolve_router",
    "shield_router",
    "verify_router",
    "websocket_router",
]
