"""Application layer data transfer objects.

DTOs carry data between the API layer, application services, and
infrastructure repositories. They are plain dataclasses — no Pydantic
validation here (that lives in the API schemas layer).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(slots=True)
class VerifyRequestDTO:
    """Input for creating a verification request."""

    order_id: str
    amount_paise: int
    callback_url: Optional[str] = None
    idempotency_key: Optional[str] = None


@dataclass(slots=True)
class VerifyResponseDTO:
    """Output for a verification request."""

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


@dataclass(slots=True)
class EvidenceRecordDTO:
    """A single evidence record in the chain."""

    evidence_id: str
    verification_id: str
    previous_chain_hash: str
    request_hash: str
    response_hash: str
    chain_hash: str
    created_at: datetime
    chain_valid: bool


@dataclass(slots=True)
class EvidenceResponseDTO:
    """Output for the evidence endpoint."""

    verification_id: str
    chain_valid: bool
    chain_length: int
    records: list[EvidenceRecordDTO]


@dataclass(slots=True)
class MerchantDTO:
    """Merchant data transfer object."""

    id: str
    name: str
    is_active: bool
    created_at: datetime


@dataclass(slots=True)
class CreateVerificationResult:
    """Result of the create-verification use case."""

    verification: VerifyResponseDTO
    evidence: Optional[EvidenceRecordDTO] = None
    state_changed: bool = False


@dataclass(slots=True)
class GetVerificationResult:
    """Result of the get-verification use case."""

    verification: Optional[VerifyResponseDTO] = None


@dataclass(slots=True)
class GetEvidenceResult:
    """Result of the get-evidence use case."""

    evidence: Optional[EvidenceResponseDTO] = None
