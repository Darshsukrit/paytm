"""Merchant domain entity.

A merchant is a tenant-level identity that owns verification requests.
API keys are scoped to a merchant and hashed with argon2id.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class Merchant:
    """A Paytm Rakshak merchant (tenant).

    api_key_lookup is a SHA256 of the plain API key used for O(1) lookup;
    api_key_hash is the argon2id hash used for constant-time verification.
    """

    id: str
    api_key_lookup: str
    api_key_hash: str
    name: str
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    version: int = 0

    @classmethod
    def create(cls, name: str, api_key_lookup: str, api_key_hash: str) -> "Merchant":
        return cls(
            id=str(uuid4()),
            api_key_lookup=api_key_lookup,
            api_key_hash=api_key_hash,
            name=name,
        )

    def verify_api_key(self, provided_key: str, ph: Any) -> bool:
        """Verify a plain API key against the stored argon2id hash."""
        try:
            ph.verify(self.api_key_hash, provided_key)
            return True
        except Exception:
            return False
