"""Merchant-scoped JWT APIs for the complete Verify workflow."""

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.api.schemas.cases import (
    AnalysisResponse,
    AnalyzeRequest,
    AuditResponse,
    CaseListResponse,
    CaseResponse,
    CreateCaseRequest,
    EvidenceResponse,
)
from rakshak_verify.application.services.case_service import CaseService
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.role import Role
from rakshak_verify.infrastructure.database.repositories.cases import SqlAlchemyCaseRepository
from rakshak_verify.infrastructure.di import Container
from rakshak_verify.infrastructure.storage.database_adapter import DatabaseEvidenceStorage
from rakshak_verify.modules.ai_gateway.gateway import AIGateway

router = APIRouter(prefix="/api/v1/verify/cases", tags=["Verify cases"])


def idempotency_key(
    value: str = Header(
        alias="Idempotency-Key",
        description=(
            "16-64 characters: letters, digits, underscores, or hyphens. "
            "Reuse only for the same payload."
        ),
    ),
) -> str:
    try:
        return str(IdempotencyKey(value))
    except ValueError as exc:
        raise HTTPException(400, "Invalid Idempotency-Key") from exc


async def case_service(
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> CaseService:
    return CaseService(
        cases=SqlAlchemyCaseRepository(session),
        verifications=container.verification_repo(session),
        verification_service=container.verification_service(session),
        audit=container.audit_repo(session),
    )


async def analysis_service(
    case_id: str,
    service: CaseService = Depends(case_service),
    session: AsyncSession = Depends(get_db_session),
) -> AsyncIterator[CaseService]:
    gateway = AIGateway(DatabaseEvidenceStorage(session, case_id))
    service.gateway = gateway
    try:
        yield service
    finally:
        await gateway.aclose()


def require_writer(user: User = Depends(get_current_user)) -> User:
    if user.role not in {Role.MERCHANT, Role.MERCHANT_OWNER, Role.ADMINISTRATOR}:
        raise HTTPException(403, "This role has read-only Verify access")
    return user


@router.post("", response_model=CaseResponse, status_code=201)
async def create_case(
    body: CreateCaseRequest,
    key: str = Depends(idempotency_key),
    user: User = Depends(require_writer),
    service: CaseService = Depends(case_service),
) -> CaseResponse:
    return await service.create(user.merchant_id, body, key)


@router.get("", response_model=CaseListResponse)
async def list_cases(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    service: CaseService = Depends(case_service),
) -> CaseListResponse:
    return await service.list(user.merchant_id, limit, offset)


@router.get("/{case_id}", response_model=CaseResponse)
async def get_case(
    case_id: str,
    user: User = Depends(get_current_user),
    service: CaseService = Depends(case_service),
) -> CaseResponse:
    return await service.get(user.merchant_id, case_id)


@router.post("/{case_id}/evidence", response_model=EvidenceResponse, status_code=201)
async def upload_evidence(
    case_id: str,
    file: UploadFile = File(),
    user: User = Depends(require_writer),
    service: CaseService = Depends(case_service),
) -> EvidenceResponse:
    # Check ownership before reading the file or invoking an external service.
    await service.owned_case(user.merchant_id, case_id)
    try:
        content = await file.read(10 * 1024 * 1024 + 1)
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(413, "Evidence exceeds the 10 MiB limit")
        return await service.upload(user.merchant_id, case_id, content)
    finally:
        await file.close()


@router.post("/{case_id}/analyze", response_model=AnalysisResponse)
async def analyze_case(
    case_id: str,
    body: AnalyzeRequest,
    key: str = Depends(idempotency_key),
    user: User = Depends(require_writer),
    service: CaseService = Depends(analysis_service),
) -> AnalysisResponse:
    return await service.analyze(user.merchant_id, case_id, body.evidence_id, key)


@router.get("/{case_id}/audit", response_model=AuditResponse)
async def case_audit(
    case_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    service: CaseService = Depends(case_service),
) -> AuditResponse:
    return await service.audit(user.merchant_id, case_id, limit, offset)
