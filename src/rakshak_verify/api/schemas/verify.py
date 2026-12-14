"""Pydantic schemas for verification API request/response."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class VerifyRequest(BaseModel):
    """POST /v1/verify request body."""

    order_id: str = Field(..., min_length=1, max_length=255, description="Merchant order ID")
    amount_paise: int = Field(..., ge=0, description="Amount in integer paise (1 INR = 100 paise)")
    callback_url: Optional[str] = Field(
        default=None, max_length=500, description="Optional callback URL"
    )
    idempotency_key: Optional[str] = Field(
        default=None,
        min_length=16,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_-]{16,64}$",
        description="Idempotency key: 16-64 chars, alphanumeric with _ and -",
    )

    @field_validator("amount_paise")
    @classmethod
    def _amount_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("amount_paise must be non-negative")
        return v


class VerifyResponse(BaseModel):
    """POST /v1/verify response body."""

    verification_id: str
    merchant_id: str
    order_id: str
    amount_paise: int
    state: str
    created_at: datetime
    updated_at: datetime
    version: int
    provider_order_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class VerificationGetResponse(BaseModel):
    """GET /v1/verify/{verification_id} response body."""

    verification_id: str
    merchant_id: str
    order_id: str
    amount_paise: int
    state: str
    created_at: datetime
    updated_at: datetime
    version: int
    provider_order_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class EvidenceRecord(BaseModel):
    """A single evidence record in the chain."""

    evidence_id: str
    verification_id: str
    previous_chain_hash: str
    request_hash: str
    response_hash: str
    chain_hash: str
    created_at: datetime
    chain_valid: bool


class EvidenceResponse(BaseModel):
    """GET /v1/verify/{verification_id}/evidence response body."""

    verification_id: str
    chain_valid: bool
    chain_length: int
    records: list[EvidenceRecord]
