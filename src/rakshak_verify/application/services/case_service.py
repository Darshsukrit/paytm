"""Verify case orchestration: private upload, extraction, provider reconciliation."""

import hashlib
import json
from typing import Protocol
from uuid import uuid4

from rakshak_verify.api.schemas.ai_extraction import ExtractionOutcome
from rakshak_verify.api.schemas.cases import (
    AnalysisResponse,
    AuditResponse,
    CaseListResponse,
    CaseResponse,
    CreateCaseRequest,
    EvidenceResponse,
)
from rakshak_verify.application.case_repository import CaseRepository
from rakshak_verify.application.dto import VerifyRequestDTO, VerifyResponseDTO
from rakshak_verify.application.repositories import AuditRepository, VerificationRepository
from rakshak_verify.application.services.verification_service import (
    VerificationService,
    _dto_from_verification,
)
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.exceptions import DuplicateRequest
from rakshak_verify.domain.services.image_quality import validate_and_detect_evidence
from rakshak_verify.domain.value_objects.verification_state import VerificationState


class ExtractionGateway(Protocol):
    async def extract_case_evidence(
        self,
        storage_id: str,
        merchant_id: str,
        evidence_id: str,
        case_id: str | None = None,
        correlation_id: str | None = None,
    ) -> ExtractionOutcome: ...


class CaseNotFound(Exception):
    pass


class InvalidEvidence(ValueError):
    pass


def case_response(dto: VerifyResponseDTO) -> CaseResponse:
    return CaseResponse(
        is_simulated=dto.is_simulated,
        case_id=dto.verification_id,
        merchant_id=dto.merchant_id,
        order_id=dto.order_id,
        amount_paise=dto.amount_paise,
        state=VerificationState(dto.state),
        created_at=dto.created_at,
        updated_at=dto.updated_at,
        version=dto.version,
        last_transition_reason=dto.last_transition_reason,
    )


class CaseService:
    def __init__(
        self,
        cases: CaseRepository,
        verifications: VerificationRepository,
        verification_service: VerificationService,
        audit: AuditRepository,
        gateway: ExtractionGateway | None = None,
    ) -> None:
        self.cases = cases
        self.verifications = verifications
        self.verification_service = verification_service
        self.audit_repo = audit
        self.gateway = gateway

    async def owned_case(self, merchant_id: str, case_id: str) -> VerificationRequest:
        case = await self.cases.lock_case(merchant_id, case_id)
        if case is None:
            raise CaseNotFound
        return case

    async def create(self, merchant_id: str, body: CreateCaseRequest, key: str) -> CaseResponse:
        await self.cases.lock_merchant(merchant_id)
        result = await self.verification_service.create_verification(
            merchant_id,
            VerifyRequestDTO(
                order_id=body.order_id,
                amount_paise=body.amount_paise,
                idempotency_key=key,
            ),
            query_provider=False,
        )
        return case_response(result.verification)

    async def get(self, merchant_id: str, case_id: str) -> CaseResponse:
        response = case_response(
            _dto_from_verification(await self.owned_case(merchant_id, case_id))
        )
        response.evidence = await self.cases.list_evidence(merchant_id, case_id)
        latest = await self.cases.latest_analysis(merchant_id, case_id)
        response.extracted_claim = latest.candidate_claims if latest else None
        return response

    async def list(self, merchant_id: str, limit: int, offset: int) -> CaseListResponse:
        cases = await self.verifications.list_by_merchant(merchant_id, limit, offset)
        return CaseListResponse(
            items=[case_response(_dto_from_verification(case)) for case in cases],
            limit=limit,
            offset=offset,
        )

    async def upload(self, merchant_id: str, case_id: str, content: bytes) -> EvidenceResponse:
        await self.owned_case(merchant_id, case_id)
        mime, error, _ = validate_and_detect_evidence(content, 10 * 1024 * 1024)
        if error or mime is None:
            raise InvalidEvidence(error or "Invalid evidence")
        digest = hashlib.sha256(content).hexdigest()
        existing = await self.cases.list_evidence(merchant_id, case_id)
        for record in existing:
            if record.sha256 == digest:
                return record
        if len(existing) >= 5:
            raise InvalidEvidence("At most five evidence files are allowed per case")
        evidence = await self.cases.store_evidence(merchant_id, case_id, content, mime, digest)
        await self.audit_repo.create(
            merchant_id=merchant_id,
            action="evidence_uploaded",
            entity_type="case_evidence",
            entity_id=evidence.evidence_id,
            details=json.dumps({"case_id": case_id, "sha256": digest, "content_type": mime}),
        )
        return evidence

    async def analyze(
        self, merchant_id: str, case_id: str, evidence_id: str, key: str
    ) -> AnalysisResponse:
        case = await self.owned_case(merchant_id, case_id)
        previous = await self.cases.get_analysis(merchant_id, case_id, key)
        if previous:
            if previous.metadata.evidence_id != evidence_id:
                raise DuplicateRequest("Idempotency key already used with different evidence")
            return previous
        evidence = next(
            (
                item
                for item in await self.cases.list_evidence(merchant_id, case_id)
                if item.evidence_id == evidence_id
            ),
            None,
        )
        if evidence is None:
            raise CaseNotFound
        if self.gateway is None:
            raise RuntimeError("Extraction gateway is not configured")
        outcome = await self.gateway.extract_case_evidence(
            storage_id=evidence.storage_id,
            merchant_id=merchant_id,
            evidence_id=evidence_id,
            case_id=case_id,
            correlation_id=uuid4().hex,
        )
        # Persist only structured fields and fixed error text, never raw model/provider output.
        metadata = outcome.metadata.model_copy(
            update={
                "evidence_id": evidence_id,
                "evidence_sha256": evidence.sha256,
                "case_id": case_id,
                "error_detail": (
                    "Extraction could not produce complete claims"
                    if outcome.metadata.error_detail
                    else None
                ),
            }
        )
        claims = (
            outcome.result.to_reconciliation_input()
            if (outcome.result is not None and metadata.schema_valid)
            else None
        )
        verified = await self.verification_service.reconcile_existing(case, claims)
        response = AnalysisResponse(
            case=case_response(verified),
            metadata=metadata,
            candidate_claims=claims,
        )
        response.case.evidence = await self.cases.list_evidence(merchant_id, case_id)
        response.case.extracted_claim = claims
        await self.cases.save_analysis(merchant_id, case_id, key, response)
        await self.audit_repo.create(
            merchant_id=merchant_id,
            action="evidence_analyzed",
            entity_type="verification_request",
            entity_id=case_id,
            new_state=verified.state,
            details=json.dumps(
                {
                    "evidence_id": evidence_id,
                    "extraction_status": metadata.extraction_status.value,
                    "failure_category": metadata.failure_category.value,
                    "correlation_id": metadata.correlation_id,
                    "untrusted": True,
                }
            ),
        )
        return response

    async def audit(self, merchant_id: str, case_id: str, limit: int, offset: int) -> AuditResponse:
        await self.owned_case(merchant_id, case_id)
        return AuditResponse(
            items=await self.cases.audit(merchant_id, case_id, limit, offset),
            limit=limit,
            offset=offset,
        )
