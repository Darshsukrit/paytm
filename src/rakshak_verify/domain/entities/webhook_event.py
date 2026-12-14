"""WebhookEvent domain entity — represents a single provider webhook delivery.

Attributes:
- event_id: Provider's unique identifier for this event (e.g., Paytm's txnId)
- merchant_id: The merchant this event belongs to
- event_type: Type of event (ORDER_STATUS, PAYMENT_SUCCESS, etc.)
- state_before: Verification state before this webhook was processed
- state_after: Verification state after processing
- signature: Provider's signature for this event (for audit)
- delivered_at: When the event was received
- processed_at: When the event was successfully processed
- retry_count: Number of delivery attempts
- status: Processing status (PENDING, PROCESSED, FAILED, REPLAY_DETECTED)
- raw_payload: The original webhook body as received
- verification_id: Associated verification request ID (if any)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from rakshak_verify.domain.value_objects.verification_state import VerificationState


@dataclass(slots=True)
class WebhookEvent:
    """A single provider webhook delivery event."""

    event_id: str  # Provider's unique event identifier (Paytm txnId, etc.)
    merchant_id: str
    event_type: str = "ORDER_STATUS"  # e.g., ORDER_STATUS, PAYMENT_SUCCESS
    state_before: Optional[VerificationState] = None
    state_after: Optional[VerificationState] = None
    signature: Optional[str] = None
    delivered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    processed_at: Optional[datetime] = None
    retry_count: int = 0
    status: str = "PENDING"  # PENDING / PROCESSED / FAILED / REPLAY_DETECTED
    raw_payload: Optional[dict] = None
    verification_id: Optional[str] = None  # Associated verification request ID

    def mark_processed(self, new_state: VerificationState | None) -> None:
        """Mark this event as processed with the resulting state."""
        self.state_after = new_state
        self.processed_at = datetime.now(timezone.utc)
        self.status = "PROCESSED"

    def mark_failed(self, reason: str = "") -> None:
        """Mark this event as failed processing."""
        self.status = "FAILED"
        self.processed_at = datetime.now(timezone.utc)
        if reason:
            self.raw_payload = {
                **(self.raw_payload or {}),
                "failure_reason": reason,
            }

    def mark_replay_detected(self) -> None:
        """Mark this event as a replay attempt."""
        self.status = "REPLAY_DETECTED"
        self.processed_at = datetime.now(timezone.utc)

    @property
    def is_terminal(self) -> bool:
        """Return True if the event has reached a terminal status."""
        return self.status in ("PROCESSED", "FAILED", "REPLAY_DETECTED")
