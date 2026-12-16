"""Authenticated merchant-scoped Shield analysis endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.api.routes.cases import idempotency_key
from rakshak_verify.api.schemas.protection import (
    HistoryOutput,
    QrInput,
    ShieldInput,
    ShieldList,
    ShieldOutput,
    SmsInput,
)
from rakshak_verify.application.services.shield_service import ShieldService
from rakshak_verify.domain.entities.user import User
from rakshak_verify.infrastructure.di import Container

router = APIRouter(prefix="/shield", tags=["Shield"])


def service(
    session: AsyncSession = Depends(get_db_session),
    container: Container = Depends(get_container_dep),
) -> ShieldService:
    return ShieldService(session, container.settings.environment)


@router.get("/config")
async def config(
    user: User = Depends(get_current_user), container: Container = Depends(get_container_dep)
) -> dict[str, bool]:
    return {"mock_enabled": container.settings.environment == "development"}


@router.post("/analyze", response_model=ShieldOutput, status_code=201)
async def analyze(
    body: ShieldInput,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ShieldService = Depends(service),
) -> ShieldOutput:
    return await svc.analyze(user, body, key)


@router.get("/analyses", response_model=ShieldList)
async def analyses(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    svc: ShieldService = Depends(service),
) -> ShieldList:
    return await svc.list(user.merchant_id, limit, offset)


@router.get("/risk/{analysis_id}", response_model=ShieldOutput, include_in_schema=False)
@router.get("/analyses/{analysis_id}", response_model=ShieldOutput)
async def detail(
    analysis_id: str, user: User = Depends(get_current_user), svc: ShieldService = Depends(service)
) -> ShieldOutput:
    return await svc.get(user.merchant_id, analysis_id)


@router.get("/analyses/{analysis_id}/history", response_model=HistoryOutput)
async def history(
    analysis_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    svc: ShieldService = Depends(service),
) -> HistoryOutput:
    await svc.get(user.merchant_id, analysis_id)
    return await svc.repo.history(user.merchant_id, "shield_analysis", analysis_id, limit, offset)


@router.post("/sms/analyze", response_model=ShieldOutput, status_code=201)
async def sms(
    body: SmsInput,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ShieldService = Depends(service),
) -> ShieldOutput:
    return await svc.analyze(
        user,
        ShieldInput(
            input_type="sms", text=body.sms_text, data_mode=body.data_mode, consent=body.consent
        ),
        key,
    )


@router.post("/qr/analyze", response_model=ShieldOutput, status_code=201)
async def qr(
    body: QrInput,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ShieldService = Depends(service),
) -> ShieldOutput:
    return await svc.analyze(
        user,
        ShieldInput(
            input_type="qr_context",
            text=body.qr_data,
            data_mode=body.data_mode,
            consent=body.consent,
        ),
        key,
    )
