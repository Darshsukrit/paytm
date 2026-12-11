"""Verification API routes — POST /v1/verify, GET /v1/verify/{id}, GET /v1/verify/{id}/evidence.

All routes enforce merchant-level tenant isolation via the authenticated
merchant's ID. Errors use RFC 7807 Problem Details format.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Header, HTTPException, Path, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_current_merchant, get_db_session
from rakshak_verify.api.schemas.error import ProblemDetail, problem
from rakshak_verify.api.schemas.verify import (
    EvidenceRecord,
    EvidenceResponse,
    VerificationGetResponse,
    VerifyRequest,
    VerifyResponse,
)
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.infrastructure.di import Container

VerifyResponseOrError = VerifyResponse | JSONResponse
GetResponseOrError = VerificationGetResponse | JSONResponse
EvidenceResponseOrError = EvidenceResponse | JSONResponse

router = APIRouter(prefix="/v1/verify")


@router.post(
    "",
    response_model=VerifyResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ProblemDetail},
        401: {"model": ProblemDetail},
        409: {"model": ProblemDetail},
        503: {"model": ProblemDetail},
    },
)
async def create_verification(
    body: VerifyRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_merchant: Merchant = Depends(get_current_merchant),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> VerifyResponseOrError:
    """Create a payment verification request.

    Queries the Paytm provider, transitions the verification state,
    and records a cryptographic evidence link.
    """
    # Validate idempotency key format if provided
    if idempotency_key is not None:
        if not re.match(r"^[a-zA-Z0-9_-]{16,64}$", idempotency_key):
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content=problem(
                    status_code=400,
                    title="Invalid idempotency key",
                    detail="Idempotency-Key must be 16-64 chars, alphanumeric with _ and -",
                ).model_dump(),
            )

    use_case = container.create_verification_use_case(session)

    try:
        result = await use_case.execute(
            merchant_id=current_merchant.id,
            order_id=body.order_id,
            amount_paise=body.amount_paise,
            callback_url=body.callback_url,
            idempotency_key=idempotency_key,
        )
    except ValueError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=problem(
                status_code=400,
                title="Bad request",
                detail=str(exc),
            ).model_dump(),
        )

    return VerifyResponse(
        verification_id=result.verification.verification_id,
        merchant_id=result.verification.merchant_id,
        order_id=result.verification.order_id,
        amount_paise=result.verification.amount_paise,
        state=result.verification.state,
        created_at=result.verification.created_at,
        updated_at=result.verification.updated_at,
        version=result.verification.version,
        provider_order_id=result.verification.provider_order_id,
        error_code=result.verification.error_code,
        error_message=result.verification.error_message,
    )


@router.get(
    "/{verification_id}",
    response_model=VerificationGetResponse,
    responses={
        401: {"model": ProblemDetail},
        404: {"model": ProblemDetail},
        403: {"model": ProblemDetail},
    },
)
async def get_verification(
    verification_id: str = Path(..., description="Verification ID"),
    current_merchant: Merchant = Depends(get_current_merchant),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> GetResponseOrError:
    """Retrieve a verification request with merchant-level tenant isolation."""
    use_case = container.get_verification_use_case(session)
    result = await use_case.execute(
        merchant_id=current_merchant.id,
        verification_id=verification_id,
    )
    if result.verification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=problem(
                status_code=404,
                title="Not found",
                detail="Verification not found or access denied",
            ).model_dump(),
        )
    return VerificationGetResponse(
        verification_id=result.verification.verification_id,
        merchant_id=result.verification.merchant_id,
        order_id=result.verification.order_id,
        amount_paise=result.verification.amount_paise,
        state=result.verification.state,
        created_at=result.verification.created_at,
        updated_at=result.verification.updated_at,
        version=result.verification.version,
        provider_order_id=result.verification.provider_order_id,
        error_code=result.verification.error_code,
        error_message=result.verification.error_message,
    )


@router.get(
    "/{verification_id}/evidence",
    response_model=EvidenceResponse,
    responses={
        401: {"model": ProblemDetail},
        404: {"model": ProblemDetail},
        403: {"model": ProblemDetail},
    },
)
async def get_evidence(
    verification_id: str = Path(..., description="Verification ID"),
    current_merchant: Merchant = Depends(get_current_merchant),
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> EvidenceResponseOrError:
    """Retrieve the evidence chain with read-time integrity verification.

    Every link's chain_hash is recomputed and compared to the stored value.
    chain_valid is false if any link fails verification.
    """
    # Verify ownership before returning evidence
    get_vc = container.get_verification_use_case(session)
    check = await get_vc.execute(
        merchant_id=current_merchant.id,
        verification_id=verification_id,
    )
    if check.verification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=problem(
                status_code=404,
                title="Not found",
                detail="Verification not found or access denied",
            ).model_dump(),
        )

    get_ev = container.get_evidence_use_case(session)
    result = await get_ev.execute(
        merchant_id=current_merchant.id,
        verification_id=verification_id,
    )
    if result.evidence is None:
        return EvidenceResponse(
            verification_id=verification_id,
            chain_valid=True,
            chain_length=0,
            records=[],
        )

    ev = result.evidence
    return EvidenceResponse(
        verification_id=ev.verification_id,
        chain_valid=ev.chain_valid,
        chain_length=ev.chain_length,
        records=[
            EvidenceRecord(
                evidence_id=r.evidence_id,
                verification_id=r.verification_id,
                previous_chain_hash=r.previous_chain_hash,
                request_hash=r.request_hash,
                response_hash=r.response_hash,
                chain_hash=r.chain_hash,
                created_at=r.created_at,
                chain_valid=r.chain_valid,
            )
            for r in ev.records
        ],
    )
