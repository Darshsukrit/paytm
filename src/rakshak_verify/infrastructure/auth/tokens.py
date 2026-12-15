"""JWT access token operations — issue and validate tokens."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt  # type: ignore[import-untyped]

from rakshak_verify.infrastructure.config.settings import Settings


def create_access_token(
    subject: str,
    settings: Settings,
    extra: Optional[dict[str, object]] = None,
) -> str:
    """Issue a signed JWT access token for the given subject (user id)."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload: dict[str, object] = {"sub": subject, "iat": now, "exp": expire}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)  # type: ignore[no-any-return]


def decode_access_token(token: str, settings: Settings) -> Optional[dict[str, object]]:
    """Validate and decode a JWT access token. Returns None on any failure."""
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require_exp": True, "require_sub": True, "require_iat": True},
        )  # type: ignore[no-any-return]
    except JWTError:
        return None
