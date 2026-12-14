"""Notification service — handles notification creation, delivery, retries, and tracking.

Notifications originate from backend workflows and are delivered through
configured channels (in-app, WebSocket, TTS). Delivery is tracked with
retries and failure recording.
"""

from __future__ import annotations

import logging
from typing import Optional

from rakshak_verify.application.repositories import NotificationRepository
from rakshak_verify.domain.entities.notification import (
    Notification,
    NotificationChannel,
    NotificationEventType,
    NotificationStatus,
)
from rakshak_verify.infrastructure.adapters.tts import TTSAdapterProtocol, TTSRequest

logger = logging.getLogger(__name__)


# Default notification templates for verification events
NOTIFICATION_TEMPLATES: dict[NotificationEventType, dict[NotificationChannel, tuple[str, str]]] = {
    NotificationEventType.VERIFICATION_REQUEST_RECEIVED: {
        NotificationChannel.IN_APP: (
            "Verification Started",
            "Payment verification for order {order_id} has been initiated.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Verification Started",
            "Payment verification for order {order_id} has been initiated.",
        ),
    },
    NotificationEventType.EVIDENCE_PROCESSING_STARTED: {
        NotificationChannel.IN_APP: (
            "Evidence Processing",
            "Evidence for order {order_id} is being processed.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Evidence Processing",
            "Evidence for order {order_id} is being processed.",
        ),
    },
    NotificationEventType.PAYMENT_VERIFIED: {
        NotificationChannel.IN_APP: (
            "Payment Verified",
            "Payment of {amount} for order {order_id} has been verified.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Payment Verified",
            "Payment of {amount} for order {order_id} has been verified.",
        ),
        NotificationChannel.TTS: (
            "Payment Verified",
            "Payment of {amount} received.",
        ),
    },
    NotificationEventType.PAYMENT_PENDING: {
        NotificationChannel.IN_APP: (
            "Payment Pending",
            "Payment confirmation for order {order_id} is pending.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Payment Pending",
            "Payment confirmation for order {order_id} is pending.",
        ),
        NotificationChannel.TTS: (
            "Payment Pending",
            "Payment confirmation is pending.",
        ),
    },
    NotificationEventType.PAYMENT_MISMATCH: {
        NotificationChannel.IN_APP: (
            "Payment Mismatch",
            "Payment details for order {order_id} do not match expected values.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Payment Mismatch",
            "Payment details for order {order_id} do not match expected values.",
        ),
        NotificationChannel.TTS: (
            "Payment Mismatch",
            "Payment details do not match.",
        ),
    },
    NotificationEventType.TRANSACTION_NOT_FOUND: {
        NotificationChannel.IN_APP: (
            "Transaction Not Found",
            "Payment for order {order_id} could not be confirmed.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Transaction Not Found",
            "Payment for order {order_id} could not be confirmed.",
        ),
        NotificationChannel.TTS: (
            "Transaction Not Found",
            "Payment could not be confirmed.",
        ),
    },
    NotificationEventType.POSSIBLE_DUPLICATE: {
        NotificationChannel.IN_APP: (
            "Possible Duplicate",
            "Payment for order {order_id} may be a duplicate transaction.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Possible Duplicate",
            "Payment for order {order_id} may be a duplicate transaction.",
        ),
        NotificationChannel.TTS: (
            "Possible Duplicate",
            "Possible duplicate payment detected.",
        ),
    },
    NotificationEventType.PROVIDER_UNAVAILABLE: {
        NotificationChannel.IN_APP: (
            "Provider Unavailable",
            "Payment verification for order {order_id} is temporarily unavailable.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Provider Unavailable",
            "Payment verification for order {order_id} is temporarily unavailable.",
        ),
        NotificationChannel.TTS: (
            "Provider Unavailable",
            "Payment verification is temporarily unavailable.",
        ),
    },
    NotificationEventType.MANUAL_ATTENTION_REQUIRED: {
        NotificationChannel.IN_APP: (
            "Manual Attention Required",
            "Verification for order {order_id} requires manual review.",
        ),
        NotificationChannel.WEBSOCKET: (
            "Manual Attention Required",
            "Verification for order {order_id} requires manual review.",
        ),
    },
}


class NotificationService:
    """Service for managing notification lifecycle."""

    def __init__(
        self,
        notification_repo: NotificationRepository,
        tts_adapter: Optional[TTSAdapterProtocol] = None,
        ws_connection_manager: Optional["ConnectionManager"] = None,
    ) -> None:
        self._repo = notification_repo
        self._tts_adapter = tts_adapter
        self._ws_manager = ws_connection_manager

    async def create_notification(
        self,
        merchant_id: str,
        event_type: NotificationEventType,
        channel: NotificationChannel,
        data: dict,
        user_id: Optional[str] = None,
        title: Optional[str] = None,
        body: Optional[str] = None,
        max_attempts: int = 3,
    ) -> Notification:
        """Create a new notification using templates or custom content."""
        # Get template if available
        template = NOTIFICATION_TEMPLATES.get(event_type, {}).get(channel)
        if template and title is None and body is None:
            title, body = template
            # Format with data
            title = title.format(**data)
            body = body.format(**data)
        elif title is None or body is None:
            # Fallback
            title = title or event_type.value.replace("_", " ").title()
            body = body or f"Event: {event_type.value}"

        notification = Notification.create(
            merchant_id=merchant_id,
            event_type=event_type,
            channel=channel,
            title=title,
            body=body,
            data=data,
            user_id=user_id,
            max_attempts=max_attempts,
        )

        return await self._repo.create(notification)

    async def create_verification_notifications(
        self,
        merchant_id: str,
        event_type: NotificationEventType,
        order_id: str,
        amount_paise: Optional[int] = None,
        user_id: Optional[str] = None,
        channels: Optional[list[NotificationChannel]] = None,
    ) -> list[Notification]:
        """Create notifications for a verification event across multiple channels."""
        if channels is None:
            channels = [NotificationChannel.IN_APP, NotificationChannel.WEBSOCKET]

        data = {"order_id": order_id}
        if amount_paise is not None:
            rupees = amount_paise // 100
            paise = amount_paise % 100
            data["amount"] = f"₹{rupees}.{paise:02d}"

        notifications = []
        for channel in channels:
            notification = await self.create_notification(
                merchant_id=merchant_id,
                event_type=event_type,
                channel=channel,
                data=data,
                user_id=user_id,
            )
            notifications.append(notification)

        return notifications

    async def get_notifications_for_merchant(
        self, merchant_id: str, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        """Get notifications for a merchant."""
        return await self._repo.get_by_merchant(merchant_id, limit, offset)

    async def get_notifications_for_user(
        self, user_id: str, limit: int = 100, offset: int = 0
    ) -> list[Notification]:
        """Get notifications for a specific user."""
        return await self._repo.get_by_user(user_id, limit, offset)

    async def mark_as_read(self, notification_id: str) -> Optional[Notification]:
        """Mark a notification as delivered (read)."""
        return await self._repo.mark_delivered(notification_id)

    async def get_pending_deliveries(self, limit: int = 100) -> list[Notification]:
        """Get notifications pending delivery."""
        return await self._repo.get_pending_delivery(limit)

    async def retry_failed(self, notification_id: str) -> Optional[Notification]:
        """Mark a failed notification for retry."""
        notification = await self._repo.get_by_id(notification_id)
        if notification is None:
            return None

        if not notification.can_retry():
            logger.warning(
                "Notification %s cannot be retried (max attempts reached)", notification_id
            )
            return None

        updated = notification.mark_retrying()
        return await self._repo.update(updated)

    async def deliver_notification(self, notification: Notification) -> Notification:
        """Deliver a notification based on its channel.

        This method handles the actual delivery for WEBSOCKET and TTS channels.
        IN_APP notifications are stored and considered "delivered" on creation.
        """
        if notification.channel == NotificationChannel.IN_APP:
            # In-app notifications are considered delivered when created
            if notification.status == NotificationStatus.PENDING:
                return await self._repo.mark_delivered(notification.id)
            return notification

        elif notification.channel == NotificationChannel.WEBSOCKET:
            return await self._deliver_websocket(notification)

        elif notification.channel == NotificationChannel.TTS:
            return await self._deliver_tts(notification)

        else:
            # Unknown channel - mark as failed
            logger.warning("Unknown notification channel: %s", notification.channel)
            return await self._repo.mark_failed(notification.id, f"Unknown channel: {notification.channel}")

    async def _deliver_websocket(self, notification: Notification) -> Notification:
        """Deliver notification via WebSocket to connected clients."""
        if self._ws_manager is None:
            logger.warning("WebSocket manager not available, marking notification as failed")
            return await self._repo.mark_failed(notification.id, "WebSocket manager not configured")

        try:
            payload = {
                "notification_id": notification.id,
                "event_type": notification.event_type.value,
                "title": notification.title,
                "body": notification.body,
                "data": notification.data,
                "timestamp": notification.created_at.isoformat(),
            }

            sent_count = await self._ws_manager.broadcast_to_merchant(
                merchant_id=notification.merchant_id,
                event_type=notification.event_type,
                payload=payload,
            )

            if sent_count > 0:
                logger.debug("WebSocket notification %s delivered to %d connections", notification.id, sent_count)
                return await self._repo.mark_delivered(notification.id)
            else:
                logger.warning("No WebSocket connections for merchant %s, notification %s pending", notification.merchant_id, notification.id)
                # Keep as pending for retry
                return notification

        except Exception as e:
            logger.error("Failed to deliver WebSocket notification %s: %s", notification.id, e)
            return await self._repo.mark_failed(notification.id, f"WebSocket delivery failed: {e}")

    async def _deliver_tts(self, notification: Notification) -> Notification:
        """Deliver notification via TTS synthesis."""
        if self._tts_adapter is None:
            logger.warning("TTS adapter not available, marking notification as failed")
            return await self._repo.mark_failed(notification.id, "TTS adapter not configured")

        if not self._tts_adapter.is_configured():
            logger.warning("TTS adapter not configured, marking notification as failed")
            return await self._repo.mark_failed(notification.id, "TTS adapter not configured")

        try:
            # Synthesize speech from notification body
            tts_request = TTSRequest(
                text=notification.body,
                language=notification.data.get("language", "hi-IN"),
                speaker=notification.data.get("speaker", "meera"),
                model=notification.data.get("model", "bulbul:v1"),
            )

            tts_response = await self._tts_adapter.synthesize(tts_request)

            # Store audio data in notification data for retrieval
            import base64
            audio_base64 = base64.b64encode(tts_response.audio_data).decode("utf-8")

            notification.data["tts_audio_base64"] = audio_base64
            notification.data["tts_content_type"] = tts_response.content_type
            if tts_response.duration_seconds:
                notification.data["tts_duration_seconds"] = tts_response.duration_seconds

            updated = Notification(
                id=notification.id,
                merchant_id=notification.merchant_id,
                user_id=notification.user_id,
                event_type=notification.event_type,
                channel=notification.channel,
                title=notification.title,
                body=notification.body,
                data=notification.data,
                status=NotificationStatus.DELIVERED,
                attempts=notification.attempts,
                max_attempts=notification.max_attempts,
                last_attempt_at=notification.last_attempt_at,
                delivered_at=notification.delivered_at,
                failure_reason=None,
                created_at=notification.created_at,
                updated_at=notification.updated_at,
            )
            updated = await self._repo.update(updated)
            logger.debug("TTS notification %s synthesized and delivered", notification.id)
            return updated

        except Exception as e:
            logger.error("Failed to deliver TTS notification %s: %s", notification.id, e)
            return await self._repo.mark_failed(notification.id, f"TTS delivery failed: {e}")

    async def process_pending_deliveries(self, limit: int = 100) -> int:
        """Process all pending deliveries (for background worker).

        Returns the number of notifications processed.
        """
        pending = await self._repo.get_pending_delivery(limit)
        processed = 0

        for notification in pending:
            if notification.can_retry():
                await self.deliver_notification(notification)
                processed += 1

        return processed
