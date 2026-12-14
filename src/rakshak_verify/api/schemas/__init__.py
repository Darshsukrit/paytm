"""API schemas package."""

from rakshak_verify.api.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserResponse,
)
from rakshak_verify.api.schemas.error import ProblemDetail, problem
from rakshak_verify.api.schemas.notification import (
    MarkReadRequest,
    NotificationData,
    NotificationListResponse,
    NotificationResponse,
)
from rakshak_verify.api.schemas.verify import (
    VerificationGetResponse,
    VerifyRequest,
    VerifyResponse,
)

__all__ = [
    "LoginRequest",
    "LoginResponse",
    "MarkReadRequest",
    "NotificationData",
    "NotificationListResponse",
    "NotificationResponse",
    "ProblemDetail",
    "RegisterRequest",
    "UserResponse",
    "VerifyRequest",
    "VerifyResponse",
    "VerificationGetResponse",
    "problem",
]
