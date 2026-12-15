"""Signed Paytm callbacks trigger a fresh authoritative status lookup."""

import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import parse_qsl

import paytmchecksum as PaytmChecksum
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.deps import get_container_dep, get_db_session
from rakshak_verify.domain.exceptions import ChecksumValidationError
from rakshak_verify.infrastructure.adapters.paytm.signatures import signed_body
from rakshak_verify.infrastructure.database.models.case_evidence import WebhookReceiptModel
from rakshak_verify.infrastructure.database.models.verification_request import (
    VerificationRequestModel,
)
from rakshak_verify.infrastructure.database.repositories.cases import SqlAlchemyCaseRepository
from rakshak_verify.infrastructure.di import Container

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/paytm")
async def paytm_webhook(
    request: Request,
    container: Container = Depends(get_container_dep),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    settings = container.settings
    if (
        settings.paytm_adapter_mode != "live"
        or not settings.paytm_merchant_key
        or not settings.paytm_merchant_id
        or not settings.paytm_tenant_id
    ):
        raise HTTPException(503, "Paytm webhook integration is not configured")
    raw = await request.body()
    if len(raw) > 65536:
        raise HTTPException(413, "Webhook payload is too large")
    try:
        content_type = request.headers.get("content-type", "").split(";")[0]
        if content_type == "application/json":
            payload = signed_body(raw.decode("utf-8"), settings.paytm_merchant_key)
            mid, order_id = payload.get("mid"), payload.get("orderId")
        elif content_type == "application/x-www-form-urlencoded":
            pairs = parse_qsl(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=100)
            payload = dict(pairs)
            if len(payload) != len(pairs):
                raise ValueError("Duplicate form keys")
            signature = payload.pop("CHECKSUMHASH", "")
            if not signature or not PaytmChecksum.verifySignature(
                payload, settings.paytm_merchant_key, signature
            ):
                raise ChecksumValidationError("Invalid signature")
            mid, order_id = payload.get("MID"), payload.get("ORDERID")
        else:
            raise HTTPException(415, "Unsupported webhook content type")
    except (ValueError, TypeError, UnicodeError, ChecksumValidationError) as exc:
        raise HTTPException(401, "Invalid Paytm callback signature") from exc
    if mid != settings.paytm_merchant_id or not isinstance(order_id, str) or not order_id:
        raise HTTPException(401, "Invalid Paytm callback scope")
    merchant_id = settings.paytm_tenant_id
    merchant = await container.merchant_repo(session).get_by_id(merchant_id)
    if merchant is None or not merchant.is_active:
        raise HTTPException(401, "Inactive merchant")
    cases = SqlAlchemyCaseRepository(session)
    await cases.lock_merchant(merchant_id)
    ids = list(
        await session.scalars(
            select(VerificationRequestModel.id)
            .where(
                VerificationRequestModel.merchant_id == merchant_id,
                VerificationRequestModel.order_id == order_id,
            )
            .order_by(VerificationRequestModel.id)
        )
    )
    if not ids:
        # A signed notification may precede case creation. Nothing is falsely verified.
        return {"status": "ignored"}
    event_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    processed = False
    for case_id in ids:
        receipt_id = hashlib.sha256(f"{merchant_id}:{case_id}:{event_hash}".encode()).hexdigest()
        if await session.get(WebhookReceiptModel, receipt_id):
            continue
        case = await cases.lock_case(merchant_id, case_id)
        if case is None:
            continue
        result = await container.verification_service(session).reconcile_existing(case)
        if result.state in {"PROVIDER_UNAVAILABLE", "UNVERIFIABLE", "PENDING"}:
            # Roll back so provider redelivery can retry the authoritative lookup.
            raise HTTPException(503, "Provider confirmation is not yet available")
        session.add(
            WebhookReceiptModel(
                id=receipt_id,
                merchant_id=merchant_id,
                case_id=case_id,
                created_at=datetime.now(timezone.utc),
            )
        )
        await container.audit_repo(session).create(
            merchant_id=merchant_id,
            action="webhook_reconciled",
            entity_type="verification_request",
            entity_id=case_id,
            new_state=result.state,
        )
        processed = True
    await session.flush()
    return {"status": "processed" if processed else "idempotent"}
