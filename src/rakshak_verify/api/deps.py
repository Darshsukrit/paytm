"""FastAPI dependencies — container, session, and authentication."""

from __future__ import annotations

import asyncio
import hashlib
import time
from typing import AsyncGenerator

from argon2 import PasswordHasher
from fastapi import HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.application.repositories import MerchantRepository, UserRepository
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.domain.entities.user import User
from rakshak_verify.infrastructure.auth.tokens import decode_access_token
from rakshak_verify.infrastructure.database.session import get_session
from rakshak_verify.infrastructure.di import Container


class _MerchantCache:
    """Thread-safe, TTL-bounded cache for authenticated merchants.

    Protects the check-then-act pattern (cache miss -> verify -> store)
    from concurrent coroutines racing on the same API key.
    Uses asyncio.Lock since all cache access happens within the event loop.
    """

    def __init__(self) -> None:
        self._cache: dict[str, tuple[Merchant, float]] = {}
        self._lock = asyncio.Lock()

    async def get(self, api_key: str) -> Merchant | None:
        async with self._lock:
            cached = self._cache.get(api_key)
            if cached is None:
                return None
            merchant, expiry = cached
            if time.monotonic() >= expiry:
                del self._cache[api_key]
                return None
            return merchant

    async def set(self, api_key: str, merchant: Merchant, ttl_seconds: float) -> None:
        async with self._lock:
            self._cache[api_key] = (merchant, time.monotonic() + ttl_seconds)


_merchant_cache = _MerchantCache()


async def _get_cached_merchant(api_key: str) -> Merchant | None:
    return await _merchant_cache.get(api_key)


async def _set_cached_merchant(api_key: str, merchant: Merchant, ttl_seconds: float) -> None:
    await _merchant_cache.set(api_key, merchant, ttl_seconds)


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

    cached = await _get_cached_merchant(api_key)
    if cached is not None:
        return cached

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

    if not await asyncio.to_thread(db_merchant.verify_api_key, api_key, ph):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    await _set_cached_merchant(api_key, db_merchant, container.settings.api_key_cache_ttl_seconds)
    return db_merchant


_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer_scheme),
) -> User:
    """Authenticate via Bearer JWT in the Authorization header.

    Flow:
      1. Extract Bearer token from Authorization header
      2. Decode and validate the JWT
      3. Look up the user by id and confirm they are active

    Returns the authenticated User (tenant-scoped by merchant_id on the entity).
    """
    authorization = request.headers.get("Authorization")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization: Bearer <token> header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[len("Bearer ") :]

    container = getattr(request.app.state, "container", None)
    if container is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Container not initialized",
        )

    payload = decode_access_token(token, container.settings)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id or not isinstance(user_id, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    async with get_session() as session:
        repo: UserRepository = container.user_repo(session)
        user: User | None = await repo.get_by_id(user_id)
        merchant = (
            await container.merchant_repo(session).get_by_id(user.merchant_id)
            if user is not None
            else None
        )

    if user is None or not user.is_active or merchant is None or not merchant.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive user",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user
