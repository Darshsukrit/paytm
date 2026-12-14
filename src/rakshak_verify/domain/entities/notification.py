"""Notification entity — represents a persistent notification for a merchant/user.

Notifications originate from backend application workflows, not frontend decisions.
Each notification tracks delivery status, retries, and failure reasons.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4


class NotificationChannel(str, Enum):
    """Delivery channel for the notification."""

    IN_APP = "in_app"
    WEBSOCKET = "websocket"
    TTS = "tts"


class NotificationStatus(str, Enum):
    """Current delivery status of the notification."""

    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
    RETRYING = "retrying"


class NotificationEventType(str, Enum):
    """Types of notification events from verification workflows."""

    VERIFICATION_REQUEST_RECEIVED = "verification_request_received"
    EVIDENCE_PROCESSING_STARTED = "evidence_processing_started"
    PAYMENT_VERIFIED = "payment_verified"
    PAYMENT_PENDING = "payment_pending"
    PAYMENT_MISMATCH = "payment_mismatch"
    TRANSACTION_NOT_FOUND = "transaction_not_found"
    POSSIBLE_DUPLICATE = "possible_duplicate"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    MANUAL_ATTENTION_REQUIRED = "manual_attention_required"


@dataclass(frozen=True, slots=True)
class Notification:
    """A persistent notification for a merchant/user.

    Notifications are created by backend workflows and delivered through
    configured channels. Delivery is tracked with retries and failure recording.
    """

    id: str
    merchant_id: str
    user_id: Optional[str]
    event_type: NotificationEventType
    channel: NotificationChannel
    title: str
    body: str
    data: dict
    status: NotificationStatus
    attempts: int
    max_attempts: int
    last_attempt_at: Optional[datetime]
    delivered_at: Optional[datetime]
    failure_reason: Optional[str]
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def create(
        merchant_id: str,
        event_type: NotificationEventType,
        channel: NotificationChannel,
        title: str,
        body: str,
        data: dict,
        user_id: Optional[str] = None,
        max_attempts: int = 3,
    ) -> Notification:
        """Create a new pending notification."""
        now = datetime.now()
        return Notification(
            id=uuid4().hex,
            merchant_id=merchant_id,
            user_id=user_id,
            event_type=event_type,
            channel=channel,
            title=title,
            body=body,
            data=data,
            status=NotificationStatus.PENDING,
            attempts=0,
            max_attempts=max_attempts,
            last_attempt_at=None,
            delivered_at=None,
            failure_reason=None,
            created_at=now,
            updated_at=now,
        )

    def mark_delivered(self) -> Notification:
        """Return a new notification marked as delivered."""
        return Notification(
            id=self.id,
            merchant_id=self.merchant_id,
            user_id=self.user_id,
            event_type=self.event_type,
            channel=self.channel,
            title=self.title,
            body=self.body,
            data=self.data,
            status=NotificationStatus.DELIVERED,
            attempts=self.attempts,
            max_attempts=self.max_attempts,
            last_attempt_at=datetime.now(),
            delivered_at=datetime.now(),
            failure_reason=None,
            created_at=self.created_at,
            updated_at=datetime.now(),
        )

    def mark_failed(self, reason: str) -> Notification:
        """Return a new notification marked as failed."""
        return Notification(
            id=self.id,
            merchant_id=self.merchant_id,
            user_id=self.user_id,
            event_type=self.event_type,
            channel=self.channel,
            title=self.title,
            body=self.body,
            data=self.data,
            status=NotificationStatus.FAILED,
            attempts=self.attempts,
            max_attempts=self.max_attempts,
            last_attempt_at=datetime.now(),
            delivered_at=None,
            failure_reason=reason,
            created_at=self.created_at,
            updated_at=datetime.now(),
        )

    def mark_retrying(self) -> Notification:
        """Return a new notification marked as retrying with incremented attempts."""
        return Notification(
            id=self.id,
            merchant_id=self.merchant_id,
            user_id=self.user_id,
            event_type=self.event_type,
            channel=self.channel,
            title=self.title,
            body=self.body,
            data=self.data,
            status=NotificationStatus.RETRYING,
            attempts=self.attempts + 1,
            max_attempts=self.max_attempts,
            last_attempt_at=datetime.now(),
            delivered_at=None,
            failure_reason=None,
            created_at=self.created_at,
            updated_at=datetime.now(),
        )

    def can_retry(self) -> bool:
        """Check if the notification can be retried."""
        retryable = (
            NotificationStatus.PENDING,
            NotificationStatus.FAILED,
            NotificationStatus.RETRYING,
        )
        return self.status in retryable and self.attempts < self.max_attempts
