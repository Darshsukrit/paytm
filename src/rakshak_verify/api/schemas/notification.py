"""Notification API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class NotificationData(BaseModel):
    """Additional data payload for a notification."""

    model_config = ConfigDict(extra="allow")

    order_id: Optional[str] = None
    amount: Optional[str] = None
    verification_id: Optional[str] = None


class NotificationResponse(BaseModel):
    """Notification response schema."""

    id: str
    merchant_id: str
    user_id: Optional[str] = None
    event_type: str
    channel: str
    title: str
    body: str
    data: NotificationData = Field(default_factory=NotificationData)
    status: str
    attempts: int
    max_attempts: int
    last_attempt_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    failure_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationListResponse(BaseModel):
    """Paginated notification list response."""

    notifications: list[NotificationResponse]
    total: int
    limit: int
    offset: int


class MarkReadRequest(BaseModel):
    """Request to mark notification as read."""

    notification_id: str
