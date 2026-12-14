"""User domain entity — identity for merchant tenant users.

A user belongs to a single merchant tenant and authenticates with username +
argon2id password hash. RBAC role determines authorized actions within the
tenant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from rakshak_verify.domain.value_objects.role import Role


@dataclass(slots=True)
class User:
    """A merchant tenant user with argon2id-hashed password."""

    id: str
    username: str
    password_hash: str
    role: Role
    merchant_id: str
    is_active: bool = True
    version: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def create(
        cls,
        username: str,
        password_hash: str,
        role: Role,
        merchant_id: str,
    ) -> "User":
        return cls(
            id=str(uuid4()),
            username=username,
            password_hash=password_hash,
            role=role,
            merchant_id=merchant_id,
            version=0,
        )

    def verify_password(self, provided_password: str, ph: Any) -> bool:
        """Verify a plain password against the stored argon2id hash."""
        try:
            ph.verify(provided_password, self.password_hash)
            return True
        except Exception:
            return False
