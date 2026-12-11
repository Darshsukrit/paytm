"""FastAPI dependencies — container, session, and authentication."""

from __future__ import annotations

import hashlib
import time
from typing import AsyncGenerator

from argon2 import PasswordHasher
from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.application.repositories import MerchantRepository
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.infrastructure.database.session import get_session
from rakshak_verify.infrastructure.di import Container

_merchant_cache: dict[str, tuple[Merchant, float]] = {}


def _get_merchant_cache() -> dict[str, tuple[Merchant, float]]:
    return _merchant_cache


def get_container_dep(request: Request) -> Container:
    """Return the DI container from app state."""
    container: Container | None = getattr(request.app.state, "container", None)
    if container is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Container not initialized",
        )
    return container


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session."""
    async with get_session() as session:
        yield session


async def get_current_merchant(request: Request) -> Merchant:
    """Authenticate via X-API-Key header using argon2id verification.

    Flow:
      1. Compute SHA256(plain_key) for O(1) merchant lookup
      2. Look up merchant by api_key_lookup
      3. Verify with argon2 PasswordHasher.verify(plain_key, stored_hash)

    Results are cached with a 5-minute TTL to mitigate argon2id CPU cost
    (P1 finding: argon2id CPU bottleneck — in-memory cache).
    """
    api_key = request.headers.get("X-API-Key")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    cache = _get_merchant_cache()
    cached = cache.get(api_key)
    if cached is not None:
        merchant, expiry = cached
        if time.monotonic() < expiry:
            return merchant

    container = getattr(request.app.state, "container", None)
    if container is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Container not initialized",
        )

    ph = PasswordHasher(
        time_cost=container.settings.argon2_time_cost,
        memory_cost=container.settings.argon2_memory_cost,
        parallelism=container.settings.argon2_parallelism,
    )

    api_key_lookup = hashlib.sha256(api_key.encode("utf-8")).hexdigest()

    async with get_session() as session:
        repo: MerchantRepository = container.merchant_repo(session)
        db_merchant: Merchant | None = await repo.get_by_api_key_lookup(api_key_lookup)

    if db_merchant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    if not db_merchant.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    if not db_merchant.verify_api_key(api_key, ph):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    expiry = time.monotonic() + container.settings.api_key_cache_ttl_seconds
    cache[api_key] = (db_merchant, expiry)
    return db_merchant
