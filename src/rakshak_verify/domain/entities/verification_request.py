"""VerificationRequest domain entity — 7-state verification state machine.

Encapsulates the financial verification lifecycle for a single order.
State transitions are validated by the domain state machine; this entity
holds current state and exposes transition methods.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from rakshak_verify.domain.entities.merchant import (
    Merchant,  # noqa: F401  (kept for import clarity)
)
from rakshak_verify.domain.exceptions import InvalidStateTransition
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import (
    TransitionReasonCode,
    VerificationState,
)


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
    is_simulated: bool = True
    version: int = 0
    callback_url: Optional[str] = None
    provider_order_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    last_transition_reason: Optional[TransitionReasonCode] = None
    transition_history: list[
        tuple[VerificationState, VerificationState, TransitionReasonCode, datetime]
    ] = field(default_factory=list)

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

    def transition_to(
        self,
        target: VerificationState,
        reason: TransitionReasonCode,
        now: Optional[datetime] = None,
    ) -> None:
        """Atomically transition to a new state, validating the machine and reason."""
        if not VerificationState.is_valid_transition(self.state, target):
            raise InvalidStateTransition(self.state.value, target.value)
        # Validate reason code for this transition
        from rakshak_verify.domain.value_objects.verification_state import (
            is_valid_transition_reason,
        )

        if not is_valid_transition_reason(self.state, target, reason):
            raise InvalidStateTransition(
                f"{self.state.value} -> {target.value} with reason {reason.value}"
            )
        now = now or datetime.now(timezone.utc)
        old_state = self.state
        self.state = target
        self.updated_at = now
        self.version += 1
        self.last_transition_reason = reason
        self.transition_history.append((old_state, target, reason, now))

    def mark_provider_unavailable(
        self, reason: TransitionReasonCode, now: Optional[datetime] = None
    ) -> None:
        self.transition_to(VerificationState.PROVIDER_UNAVAILABLE, reason, now)

    def mark_verified(self, reason: TransitionReasonCode, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.VERIFIED, reason, now)

    def mark_mismatch(self, reason: TransitionReasonCode, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.MISMATCH, reason, now)

    def mark_not_found(self, reason: TransitionReasonCode, now: Optional[datetime] = None) -> None:
        self.transition_to(VerificationState.NOT_FOUND, reason, now)

    def mark_possible_duplicate(
        self, reason: TransitionReasonCode, now: Optional[datetime] = None
    ) -> None:
        self.transition_to(VerificationState.POSSIBLE_DUPLICATE, reason, now)

    def mark_unverifiable(
        self, reason: TransitionReasonCode, now: Optional[datetime] = None
    ) -> None:
        self.transition_to(VerificationState.UNVERIFIABLE, reason, now)

    def is_terminal(self) -> bool:
        return VerificationState.is_terminal(self.state)
