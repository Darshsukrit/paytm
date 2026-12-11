"""VerificationRequest domain entity — 7-state verification state machine.

Encapsulates the financial verification lifecycle for a single order.
State transitions are validated by the domain state machine; this entity
holds current state and exposes transition methods.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from rakshak_verify.domain.entities.merchant import Merchant  # noqa: F401  (kept for import clarity)
from rakshak_verify.domain.exceptions import InvalidStateTransition
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState


@dataclass(slots=True)
class VerificationRequest:
    """A single payment verification request with 7-state lifecycle."""

    id: str
    merchant_id: str
    order_id: str
    amount: Money
    state: VerificationState
    idempotency_key: IdempotencyKey
    created_at: datetime
    updated_at: datetime
    version: int = 0
    callback_url: Optional[str] = None
    provider_order_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None

    @classmethod
    def create(
        cls,
        merchant_id: str,
        order_id: str,
        amount: Money,
        idempotency_key: IdempotencyKey,
        callback_url: Optional[str] = None,
    ) -> "VerificationRequest":
        now = datetime.now(timezone.utc)
        return cls(
            id=str(uuid4()),
            merchant_id=merchant_id,
            order_id=order_id,
            amount=amount,
            state=VerificationState.PENDING,
            idempotency_key=idempotency_key,
            created_at=now,
            updated_at=now,
            version=0,
            callback_url=callback_url,
        )

    def transition_to(self, target: VerificationState, now: Optional[datetime] = None) -> None:
        """Atomically transition to a new state, validating the machine."""
        if not VerificationState.is_valid_transition(self.state, target):
            raise InvalidStateTransition(self.state.value, target.value)
        now = now or datetime.now(timezone.utc)
        self.state = target
        self.updated_at = now
        self.version += 1

    def mark_provider_unavailable(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.PROVIDER_UNAVAILABLE, now)

    def mark_verified(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.VERIFIED, now)

    def mark_mismatch(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.MISMATCH, now)

    def mark_not_found(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.NOT_FOUND, now)

    def mark_possible_duplicate(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.POSSIBLE_DUPLICATE, now)

    def mark_unverifiable(self, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.UNVERIFIABLE, now)

    def is_terminal(self) -> bool:
        return VerificationState.is_terminal(self.state)
