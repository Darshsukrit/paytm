"""AuditLog domain entity — append-only audit trail for state changes.

Every state transition and consequential operation is recorded here with
merchant-level scope for tenant isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4


@dataclass(slots=True)
class AuditLog:
    """Append-only audit record."""

    id: str
    merchant_id: str
    action: str
    entity_type: str
    entity_id: str
    old_state: Optional[str]
    new_state: Optional[str]
    created_at: datetime
    actor: Optional[str] = None
    details: Optional[str] = None

    @classmethod
    def create(
        cls,
        merchant_id: str,
        action: str,
        entity_type: str,
        entity_id: str,
        old_state: Optional[str] = None,
        new_state: Optional[str] = None,
        actor: Optional[str] = None,
        details: Optional[str] = None,
    ) -> "AuditLog":
        return cls(
            id=str(uuid4()),
            merchant_id=merchant_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_state=old_state,
            new_state=new_state,
            actor=actor,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
