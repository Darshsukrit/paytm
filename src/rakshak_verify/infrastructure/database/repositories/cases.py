"""Transactional case locking, private evidence storage, and extraction history."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.schemas.cases import AnalysisResponse, AuditEvent, EvidenceResponse
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.infrastructure.database.models.audit_log import AuditLogModel
from rakshak_verify.infrastructure.database.models.case_evidence import (
    CaseEvidenceModel,
    ExtractionModel,
)
from rakshak_verify.infrastructure.database.models.evidence import EvidenceModel
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.verification_request import (
    VerificationRequestModel,
)
from rakshak_verify.infrastructure.database.repositories.repository import (
    SqlAlchemyVerificationRepository,
)


class SqlAlchemyCaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_merchant(self, merchant_id: str) -> None:
        await self.session.execute(
            select(MerchantModel.id).where(MerchantModel.id == merchant_id).with_for_update()
        )

    async def lock_case(self, merchant_id: str, case_id: str) -> VerificationRequest | None:
        model = await self.session.scalar(
            select(VerificationRequestModel)
            .where(
                VerificationRequestModel.id == case_id,
                VerificationRequestModel.merchant_id == merchant_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return SqlAlchemyVerificationRepository._to_entity(model) if model else None

    @staticmethod
    def evidence_response(model: CaseEvidenceModel) -> EvidenceResponse:
        return EvidenceResponse(
            evidence_id=model.id,
            storage_id=model.storage_id,
            case_id=model.case_id,
            sha256=model.sha256,
            content_type=model.content_type,
            byte_size=model.byte_size,
            created_at=model.created_at,
        )

    async def list_evidence(self, merchant_id: str, case_id: str) -> list[EvidenceResponse]:
        records = await self.session.scalars(
            select(CaseEvidenceModel)
            .where(
                CaseEvidenceModel.merchant_id == merchant_id,
                CaseEvidenceModel.case_id == case_id,
            )
            .order_by(CaseEvidenceModel.created_at, CaseEvidenceModel.id)
        )
        return [self.evidence_response(record) for record in records]

    async def store_evidence(
        self, merchant_id: str, case_id: str, content: bytes, mime: str, sha256: str
    ) -> EvidenceResponse:
        model = CaseEvidenceModel(
            id=str(uuid4()),
            storage_id=uuid4().hex,
            merchant_id=merchant_id,
            case_id=case_id,
            content=content,
            content_type=mime,
            sha256=sha256,
            byte_size=len(content),
            created_at=datetime.now(timezone.utc),
        )
        self.session.add(model)
        await self.session.flush()
        return self.evidence_response(model)

    async def get_analysis(
        self, merchant_id: str, case_id: str, key: str
    ) -> AnalysisResponse | None:
        model = await self.session.scalar(
            select(ExtractionModel).where(
                ExtractionModel.merchant_id == merchant_id,
                ExtractionModel.case_id == case_id,
                ExtractionModel.idempotency_key == key,
            )
        )
        return AnalysisResponse.model_validate(model.response) if model else None

    async def latest_analysis(self, merchant_id: str, case_id: str) -> AnalysisResponse | None:
        model = await self.session.scalar(
            select(ExtractionModel)
            .where(
                ExtractionModel.merchant_id == merchant_id,
                ExtractionModel.case_id == case_id,
            )
            .order_by(ExtractionModel.extracted_at.desc(), ExtractionModel.id.desc())
            .limit(1)
        )
        return AnalysisResponse.model_validate(model.response) if model else None

    async def save_analysis(
        self, merchant_id: str, case_id: str, key: str, response: AnalysisResponse
    ) -> None:
        meta = response.metadata
        self.session.add(
            ExtractionModel(
                id=str(uuid4()),
                merchant_id=merchant_id,
                case_id=case_id,
                idempotency_key=key,
                evidence_id=meta.evidence_id,
                extraction_status=meta.extraction_status.value,
                provider=meta.provider,
                model_version=meta.model_version,
                evidence_sha256=meta.evidence_sha256,
                extracted_at=datetime.fromisoformat(meta.extracted_at),
                schema_valid=meta.schema_valid,
                failure_category=meta.failure_category.value,
                correlation_id=meta.correlation_id,
                response=response.model_dump(mode="json"),
            )
        )
        await self.session.flush()

    async def audit(
        self, merchant_id: str, case_id: str, limit: int, offset: int
    ) -> list[AuditEvent]:
        uploaded_ids = select(CaseEvidenceModel.id).where(CaseEvidenceModel.case_id == case_id)
        provider_ids = select(EvidenceModel.id).where(EvidenceModel.verification_id == case_id)
        records = await self.session.scalars(
            select(AuditLogModel)
            .where(
                AuditLogModel.merchant_id == merchant_id,
                or_(
                    AuditLogModel.entity_id == case_id,
                    AuditLogModel.entity_id.in_(uploaded_ids),
                    AuditLogModel.entity_id.in_(provider_ids),
                ),
            )
            .order_by(AuditLogModel.created_at, AuditLogModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [AuditEvent.model_validate(record, from_attributes=True) for record in records]
