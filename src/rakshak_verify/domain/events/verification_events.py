"""Domain events — verification lifecycle events.

Events are emitted by domain entities and consumed by application services
for side effects (audit logging, notifications, cache invalidation).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState


@dataclass(frozen=True, slots=True)
class VerificationCreated:
    """Emitted when a new verification request is created."""

    event_id: str
    verification_id: str
    merchant_id: str
    order_id: str
    amount: Money
    state: VerificationState
    idempotency_key: str
    created_at: datetime

    @classmethod
    def create(
        cls,
        verification_id: str,
        merchant_id: str,
        order_id: str,
        amount: Money,
        state: VerificationState,
        idempotency_key: str,
    ) -> "VerificationCreated":
        return cls(
            event_id=str(uuid4()),
            verification_id=verification_id,
            merchant_id=merchant_id,
            order_id=order_id,
            amount=amount,
            state=state,
            idempotency_key=idempotency_key,
            created_at=datetime.now(timezone.utc),
        )


@dataclass(frozen=True, slots=True)
class VerificationStateChanged:
    """Emitted when a verification request transitions to a new state."""

    event_id: str
    verification_id: str
    merchant_id: str
    order_id: str
    old_state: VerificationState
    new_state: VerificationState
    version: int
    changed_at: datetime

    @classmethod
    def create(
        cls,
        verification_id: str,
        merchant_id: str,
        order_id: str,
        old_state: VerificationState,
        new_state: VerificationState,
        version: int,
    ) -> "VerificationStateChanged":
        return cls(
            event_id=str(uuid4()),
            verification_id=verification_id,
            merchant_id=merchant_id,
            order_id=order_id,
            old_state=old_state,
            new_state=new_state,
            version=version,
            changed_at=datetime.now(timezone.utc),
        )


@dataclass(frozen=True, slots=True)
class EvidenceRecorded:
    """Emitted when evidence is persisted for a verification."""

    event_id: str
    verification_id: str
    evidence_id: str
    chain_hash: str
    recorded_at: datetime

    @classmethod
    def create(
        cls,
        verification_id: str,
        evidence_id: str,
        chain_hash: str,
    ) -> "EvidenceRecorded":
        return cls(
            event_id=str(uuid4()),
            verification_id=verification_id,
            evidence_id=evidence_id,
            chain_hash=chain_hash,
            recorded_at=datetime.now(timezone.utc),
        )
