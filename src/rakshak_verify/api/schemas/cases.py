"""JWT Verify contract. All client and extracted values remain untrusted."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from rakshak_verify.api.schemas.ai_extraction import ExtractionMetadata
from rakshak_verify.domain.value_objects.verification_state import VerificationState


class CreateCaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(min_length=1, max_length=255, pattern=r"^[a-zA-Z0-9@_.-]+$")
    amount_paise: int = Field(strict=True, gt=0, le=2_147_483_647)


class CaseResponse(BaseModel):
    case_id: str
    merchant_id: str
    is_simulated: bool = False
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    extracted_claim: dict[str, Any] | None = None
    order_id: str
    amount_paise: int
    currency: Literal["INR"] = "INR"
    state: VerificationState
    created_at: datetime
    updated_at: datetime
    version: int
    last_transition_reason: str | None = None


class EvidenceResponse(BaseModel):
    evidence_id: str
    storage_id: str
    case_id: str
    sha256: str
    content_type: str
    byte_size: int
    created_at: datetime


class CaseListResponse(BaseModel):
    items: list[CaseResponse]
    limit: int
    offset: int


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str = Field(min_length=1, max_length=36)


class AnalysisResponse(BaseModel):
    case: CaseResponse
    metadata: ExtractionMetadata
    candidate_claims: dict[str, Any] | None = None
    untrusted: Literal[True] = True


class AuditEvent(BaseModel):
    id: str
    action: str
    entity_type: str
    entity_id: str
    old_state: str | None
    new_state: str | None
    created_at: datetime
    details: str | None


class AuditResponse(BaseModel):
    items: list[AuditEvent]
    limit: int
    offset: int
