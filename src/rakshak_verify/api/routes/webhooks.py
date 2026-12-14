"""Webhook endpoints — Paytm callback/event handling.

Provides a secure endpoint for provider webhook delivery with:
- Signature validation per provider specification
- Idempotent event processing (event_id dedup)
- Replay protection (timestamp window)
- State machine-enforced transitions
- Audit trail for every webhook processing step
- 7111 - Webhook receive endpoint
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Header, HTTPException, Request, status

from rakshak_verify.application.services.webhook_processor import WebhookProcessor
from rakshak_verify.application.use_cases.reconcile_verification import (
    ReconcileVerificationUseCase,
)
from rakshak_verify.infrastructure.dependencies import get_settings

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = logging.getLogger(__name__)


@router.post("/paytm", status_code=status.HTTP_200_OK)
async def paytm_webhook(
    request: Request,
    signature: str = Header(alias="SIGNATURE", default=""),
    timestamp: str = Header(alias="X-Paytm-Timestamp", default=""),
    x_paytm_partner_id: str = Header(alias="X-Paytm-Partner-Id", default=""),
) -> dict:
    """Paytm webhook receiver — handles ORDER_STATUS callbacks.

    Validates:
    - Provider signature (SIGNATURE header)
    - Timestamp replay protection (X-Paytm-Timestamp)
    - Merchant authentication (X-Paytm-Partner-Id)
    - Idempotent event processing (event_id dedup)
    - State machine-enforced transitions

    Returns:
    - status: "success" if event processed, "idempotent" if already processed,
      "rejected" if validation failed
    - verification_id: The associated verification request ID
    - state: The current verification state after processing
    """
    # Parse the webhook body
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        logger.error("Paytm webhook: invalid JSON body")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from exc

    merchant_id = payload.get("merchant_id", "")
    event_id = payload.get("event_id", "") or payload.get("txn_id", "")

    if not merchant_id or not event_id:
        logger.error("Paytm webhook: missing merchant_id or event_id")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required fields: merchant_id, event_id",
        )

    # Get dependencies
    from rakshak_verify.infrastructure.database.init_db import get_session
    from rakshak_verify.infrastructure.database.repositories import (
        SqlAlchemyAuditRepository,
        SqlAlchemyEvidenceRepository,
        SqlAlchemyMerchantRepository,
        SqlAlchemyVerificationRepository,
    )

    session = get_session()
    async with session() as db_session:
        merchant_repo = SqlAlchemyMerchantRepository(db_session)
        verification_repo = SqlAlchemyVerificationRepository(db_session)
        evidence_repo = SqlAlchemyEvidenceRepository(db_session)
        audit_repo = SqlAlchemyAuditRepository(db_session)

        # Initialize reconcile use case
        reconcile_use_case = ReconcileVerificationUseCase(
            verification_repo=verification_repo,
            merchant_repo=merchant_repo,
            evidence_repo=evidence_repo,
            audit_repo=audit_repo,
        )

        # Initialize webhook processor
        settings = get_settings()
        processor = WebhookProcessor(
            verification_repo=verification_repo,
            merchant_repo=merchant_repo,
            evidence_repo=evidence_repo,
            audit_repo=audit_repo,
            reconcile_use_case=reconcile_use_case,
            settings=settings,
        )

        # Process the webhook
        result = await processor.process(
            merchant_id=merchant_id,
            event_id=event_id,
            payload=payload,
            signature=signature,
            headers=dict(request.headers),
        )

        if result is None:
            # Event rejected or already processed
            # Check if it was idempotent (existing verification)
            existing = await verification_repo.get_by_order_id_and_merchant(
                payload.get("order_id", ""), merchant_id
            )
            if existing:
                return {
                    "status": "idempotent",
                    "verification_id": existing.id,
                    "state": existing.state.value,
                    "message": "Event already processed — no state change",
                }
            return {
                "status": "rejected",
                "verification_id": None,
                "state": None,
                "message": "Event rejected — signature or validation failed",
            }

        return {
            "status": "success",
            "verification_id": result.verification_id,
            "state": result.state,
            "message": "Event processed successfully",
        }
