"""Notification API routes — GET /notifications, POST /notifications/{id}/read."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.api.schemas.error import ProblemDetail, problem
from rakshak_verify.api.schemas.notification import (
    MarkReadRequest,
    NotificationListResponse,
    NotificationResponse,
)
from rakshak_verify.domain.entities.user import User
from rakshak_verify.infrastructure.di import Container

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=NotificationListResponse,
    responses={
        401: {"model": ProblemDetail},
    },
)
async def list_notifications(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationListResponse:
    """List notifications for the current user's merchant."""
    notification_service = container.notification_service(session)

    # Get notifications for the merchant
    notifications = await notification_service.get_notifications_for_merchant(
        merchant_id=current_user.merchant_id,
        limit=limit,
        offset=offset,
    )

    # Get total count (simplified - in production would use a count query)
    total = len(notifications) + offset

    return NotificationListResponse(
        notifications=[
            NotificationResponse(
                id=n.id,
                merchant_id=n.merchant_id,
                user_id=n.user_id,
                event_type=n.event_type.value,
                channel=n.channel.value,
                title=n.title,
                body=n.body,
                data=n.data,
                status=n.status.value,
                attempts=n.attempts,
                max_attempts=n.max_attempts,
                last_attempt_at=n.last_attempt_at,
                delivered_at=n.delivered_at,
                failure_reason=n.failure_reason,
                created_at=n.created_at,
                updated_at=n.updated_at,
            )
            for n in notifications
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/read",
    response_model=NotificationResponse,
    responses={
        401: {"model": ProblemDetail},
        404: {"model": ProblemDetail},
    },
)
async def mark_notification_read(
    body: MarkReadRequest,
    current_user: User = Depends(get_current_user),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> NotificationResponse | HTTPException:
    """Mark a notification as read (delivered)."""
    notification_service = container.notification_service(session)

    # Get the notification to verify ownership
    notification = await notification_service.get_notifications_for_merchant(
        merchant_id=current_user.merchant_id,
        limit=1,
        offset=0,
    )

    # Check if notification belongs to this merchant
    found = None
    for n in notification:
        if n.id == body.notification_id:
            found = n
            break

    if not found:
        # Try fetching by user as well
        user_notifications = await notification_service.get_notifications_for_user(
            user_id=current_user.id,
            limit=1,
            offset=0,
        )
        for n in user_notifications:
            if n.id == body.notification_id:
                found = n
                break

    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=problem(
                status_code=404,
                title="Not found",
                detail="Notification not found",
            ).model_dump(),
        )

    # Mark as delivered
    updated = await notification_service.mark_as_read(body.notification_id)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=problem(
                status_code=404,
                title="Not found",
                detail="Notification not found",
            ).model_dump(),
        )

    return NotificationResponse(
        id=updated.id,
        merchant_id=updated.merchant_id,
        user_id=updated.user_id,
        event_type=updated.event_type.value,
        channel=updated.channel.value,
        title=updated.title,
        body=updated.body,
        data=updated.data,
        status=updated.status.value,
        attempts=updated.attempts,
        max_attempts=updated.max_attempts,
        last_attempt_at=updated.last_attempt_at,
        delivered_at=updated.delivered_at,
        failure_reason=updated.failure_reason,
        created_at=updated.created_at,
        updated_at=updated.updated_at,
    )
