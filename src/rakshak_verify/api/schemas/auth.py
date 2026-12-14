"""Pydantic schemas for authentication API request/response."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class UserResponse(BaseModel):
    """Authenticated user representation."""

    id: str
    username: str
    role: str
    merchant_id: str
    is_active: bool
    created_at: datetime


class LoginRequest(BaseModel):
    """POST /auth/login request body."""

    username: str = Field(..., min_length=1, max_length=255, description="Username")
    password: str = Field(..., min_length=1, description="Password")


class LoginResponse(BaseModel):
    """POST /auth/login response body."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105 — standard OAuth2 bearer token type, not a secret
    user: UserResponse


class RegisterRequest(BaseModel):
    """POST /auth/register request body."""

    username: str = Field(..., min_length=1, max_length=255, description="Username")
    password: str = Field(..., min_length=8, max_length=128, description="Password")
    role: str = Field(
        ...,
        description="Role: merchant, merchant_owner, support_agent, risk_analyst, administrator",
    )
    merchant_id: str = Field(..., min_length=1, max_length=36, description="Merchant tenant ID")
