"""Authenticated grievance intake and reviewer actions."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_user, get_db_session
from rakshak_verify.api.routes.cases import idempotency_key
from rakshak_verify.api.schemas.protection import (
    CaseAction,
    ComplaintInput,
    DisputeList,
    DisputeOutput,
    HistoryOutput,
    PolicyOutput,
)
from rakshak_verify.application.services.protection_errors import WorkflowError, require_mode
from rakshak_verify.application.services.resolve_service import ResolveService
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.services.complaint_classifier import classify_complaint
from rakshak_verify.infrastructure.di import Container

router = APIRouter(prefix="/resolve", tags=["Resolve"])


def service(
    session: AsyncSession = Depends(get_db_session),
    container: Container = Depends(get_container_dep),
) -> ResolveService:
    return ResolveService(session, container.settings.environment)


@router.get("/config")
async def config(
    user: User = Depends(get_current_user), container: Container = Depends(get_container_dep)
) -> dict[str, bool]:
    return {"mock_enabled": container.settings.environment == "development"}


@router.post("/complaint", response_model=DisputeOutput, status_code=201, include_in_schema=False)
@router.post("/case", response_model=DisputeOutput, status_code=201, include_in_schema=False)
@router.post("/cases", response_model=DisputeOutput, status_code=201)
async def create(
    body: ComplaintInput,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ResolveService = Depends(service),
) -> DisputeOutput:
    return await svc.create(user, body, key)


@router.post("/classify")
async def classify(
    body: ComplaintInput,
    user: User = Depends(get_current_user),
    container: Container = Depends(get_container_dep),
) -> dict[str, str]:
    require_mode(body.data_mode, container.settings.environment)
    return {
        "category": classify_complaint(body.complaint_text).value,
        "method": "deterministic_rules",
    }


@router.get("/cases", response_model=DisputeList)
async def cases(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    svc: ResolveService = Depends(service),
) -> DisputeList:
    return await svc.list(user, limit, offset)


@router.get("/case/{case_id}", response_model=DisputeOutput, include_in_schema=False)
@router.get("/cases/{case_id}", response_model=DisputeOutput)
async def detail(
    case_id: str, user: User = Depends(get_current_user), svc: ResolveService = Depends(service)
) -> DisputeOutput:
    return await svc.get(user, case_id)


@router.get("/case/{case_id}/policy", response_model=PolicyOutput, include_in_schema=False)
@router.get("/cases/{case_id}/policy", response_model=PolicyOutput)
async def policy(
    case_id: str, user: User = Depends(get_current_user), svc: ResolveService = Depends(service)
) -> PolicyOutput:
    return (await svc.get(user, case_id)).policy


@router.put("/case/{case_id}/state", response_model=DisputeOutput, include_in_schema=False)
@router.post("/cases/{case_id}/actions", response_model=DisputeOutput)
async def action(
    case_id: str,
    body: CaseAction,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ResolveService = Depends(service),
) -> DisputeOutput:
    return await svc.act(user, case_id, body, key)


@router.get("/case/{case_id}/history", response_model=HistoryOutput, include_in_schema=False)
@router.get("/cases/{case_id}/history", response_model=HistoryOutput)
async def history(
    case_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    svc: ResolveService = Depends(service),
) -> HistoryOutput:
    await svc.owned(user.merchant_id, case_id)
    return await svc.repo.history(user.merchant_id, "dispute_case", case_id, limit, offset)


@router.post("/case/{case_id}/approval", response_model=DisputeOutput, include_in_schema=False)
@router.post("/cases/{case_id}/approval", response_model=DisputeOutput)
async def approval(
    case_id: str,
    body: CaseAction,
    key: str = Depends(idempotency_key),
    user: User = Depends(get_current_user),
    svc: ResolveService = Depends(service),
) -> DisputeOutput:
    if body.action not in {"approve", "reject"}:
        raise WorkflowError(422, "Approval action must be approve or reject")
    return await svc.act(user, case_id, body, key)
