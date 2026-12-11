"""Verification application service — orchestrates the verification flow.

Coordinates domain entities, repositories, and the Paytm adapter port.
All financial rules and state transitions live in the domain layer; this
service is purely an orchestrator with transaction boundaries.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Optional

from rakshak_verify.application.dto import (
    CreateVerificationResult,
    EvidenceRecordDTO,
    EvidenceResponseDTO,
    GetEvidenceResult,
    GetVerificationResult,
    VerifyRequestDTO,
    VerifyResponseDTO,
)
from rakshak_verify.application.repositories import (
    AuditRepository,
    EvidenceRepository,
    MerchantRepository,
    VerificationRepository,
)
from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.exceptions import (
    ChecksumValidationError,
    DuplicateRequest,
    ProviderResponseError,
    ProviderUnavailableError,
)
from rakshak_verify.domain.services.paytm_adapter_protocol import (
    PaytmAdapterProtocol,
    PaytmAdapterResult,
    PaytmOrderStatusRequest,
)
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState

logger = logging.getLogger(__name__)


def _dto_from_verification(v: VerificationRequest) -> VerifyResponseDTO:
    return VerifyResponseDTO(
        verification_id=v.id,
        merchant_id=v.merchant_id,
        order_id=v.order_id,
        amount_paise=v.amount.paise,
        state=v.state.value,
        created_at=v.created_at,
        updated_at=v.updated_at,
        version=v.version,
        provider_order_id=v.provider_order_id,
        error_code=v.error_code,
        error_message=v.error_message,
    )


def _evidence_dto(e: Evidence, chain_valid: bool) -> EvidenceRecordDTO:
    return EvidenceRecordDTO(
        evidence_id=e.id,
        verification_id=e.verification_id,
        previous_chain_hash=e.previous_chain_hash,
        request_hash=e.request_hash,
        response_hash=e.response_hash,
        chain_hash=e.chain_hash,
        created_at=e.created_at,
        chain_valid=chain_valid,
    )


def _hash_value(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class VerificationService:
    """Orchestrates create/get/evidence for verification requests."""

    def __init__(
        self,
        merchant_repo: MerchantRepository,
        verification_repo: VerificationRepository,
        evidence_repo: EvidenceRepository,
        audit_repo: AuditRepository,
        paytm_adapter: PaytmAdapterProtocol,
    ) -> None:
        self._merchant_repo = merchant_repo
        self._verification_repo = verification_repo
        self._evidence_repo = evidence_repo
        self._audit_repo = audit_repo
        self._paytm = paytm_adapter

    async def create_verification(
        self,
        merchant_id: str,
        dto: VerifyRequestDTO,
    ) -> CreateVerificationResult:
        """Create a verification request, query Paytm, and persist evidence.

        Idempotency: if idempotency_key is provided and already processed
        for this merchant, return the existing result without side effects.
        """
        # 1. Validate merchant
        merchant = await self._merchant_repo.get_by_id(merchant_id)
        if merchant is None:
            raise ValueError(f"Merchant not found: {merchant_id}")
        if not merchant.is_active:
            raise ValueError(f"Merchant is inactive: {merchant_id}")

        # 2. Idempotency check
        if dto.idempotency_key is not None:
            key = IdempotencyKey(dto.idempotency_key)
            existing = await self._verification_repo.get_by_idempotency_key(key, merchant_id)
            if existing is not None:
                return CreateVerificationResult(
                    verification=_dto_from_verification(existing),
                    state_changed=False,
                )

        # 3. Create PENDING verification request
        amount = Money(dto.amount_paise)
        idempotency_key = IdempotencyKey(dto.idempotency_key) if dto.idempotency_key else None

        verification = VerificationRequest.create(
            merchant_id=merchant_id,
            order_id=dto.order_id,
            amount=amount,
            idempotency_key=idempotency_key,  # type: ignore[arg-type]
            callback_url=dto.callback_url,
        )
        try:
            await self._verification_repo.create(verification)
        except DuplicateRequest:
            # Another concurrent request created the same idempotency key.
            # Return the existing result for idempotent behavior.
            existing = await self._verification_repo.get_by_idempotency_key(key, merchant_id)
            if existing is not None:
                return CreateVerificationResult(
                    verification=_dto_from_verification(existing),
                    state_changed=False,
                )
            raise

        await self._audit_repo.create(
            merchant_id=merchant_id,
            action="verification_created",
            entity_type="verification_request",
            entity_id=verification.id,
            new_state=VerificationState.PENDING.value,
            details=f"order_id={dto.order_id}, amount_paise={dto.amount_paise}",
        )

        # 4. Query Paytm provider
        paytm_request = PaytmOrderStatusRequest(
            order_id=dto.order_id,
            amount_paise=dto.amount_paise,
            merchant_id=merchant_id,
        )

        evidence_dto: Optional[EvidenceRecordDTO] = None

        try:
            result = await self._paytm.query_order_status(paytm_request)
            await self._apply_provider_result(verification, result, merchant_id)
        except ProviderUnavailableError as exc:
            verification.mark_provider_unavailable()
            await self._verification_repo.update(
                verification, expected_version=verification.version - 1
            )
            await self._audit_repo.create(
                merchant_id=merchant_id,
                action="provider_unavailable",
                entity_type="verification_request",
                entity_id=verification.id,
                new_state=VerificationState.PROVIDER_UNAVAILABLE.value,
                details=str(exc),
            )
            evidence_dto = await self._record_evidence(
                verification,
                previous_hash=await self._evidence_repo.get_latest_chain_hash(verification.id),
                request_hash=_hash_value(json.dumps(paytm_request.__dict__, sort_keys=True)),
                response_hash="",
                raw_request=json.dumps(paytm_request.__dict__, sort_keys=True),
                raw_response="",
                merchant_id=merchant_id,
            )
            return CreateVerificationResult(
                verification=_dto_from_verification(verification),
                evidence=evidence_dto,
                state_changed=True,
            )
        except (ProviderResponseError, ChecksumValidationError) as exc:
            verification.mark_unverifiable()
            await self._verification_repo.update(
                verification, expected_version=verification.version - 1
            )
            await self._audit_repo.create(
                merchant_id=merchant_id,
                action="provider_error",
                entity_type="verification_request",
                entity_id=verification.id,
                new_state=VerificationState.UNVERIFIABLE.value,
                details=str(exc),
            )
            evidence_dto = await self._record_evidence(
                verification,
                previous_hash=await self._evidence_repo.get_latest_chain_hash(verification.id),
                request_hash=_hash_value(json.dumps(paytm_request.__dict__, sort_keys=True)),
                response_hash="",
                raw_request=json.dumps(paytm_request.__dict__, sort_keys=True),
                raw_response=str(exc),
                merchant_id=merchant_id,
            )
            return CreateVerificationResult(
                verification=_dto_from_verification(verification),
                evidence=evidence_dto,
                state_changed=True,
            )

        return CreateVerificationResult(
            verification=_dto_from_verification(verification),
            evidence=evidence_dto,
            state_changed=True,
        )

    async def _apply_provider_result(
        self,
        verification: VerificationRequest,
        result: PaytmAdapterResult,
        merchant_id: str,
    ) -> None:
        """Map Paytm result to a state transition and record evidence."""
        old_state = verification.state

        # Optimistic locking: version at read time
        expected_version = verification.version

        verification.transition_to(result.state)
        verification.provider_order_id = result.provider_order_id
        if result.error_code:
            verification.error_code = result.error_code
        if result.error_message:
            verification.error_message = result.error_message

        await self._verification_repo.update(verification, expected_version=expected_version)

        previous_hash = await self._evidence_repo.get_latest_chain_hash(verification.id)
        await self._record_evidence(
            verification,
            previous_hash=previous_hash,
            request_hash=_hash_value(
                json.dumps(
                    {
                        "order_id": result.order_id,
                        "amount_paise": result.amount_paise,
                        "merchant_id": merchant_id,
                    },
                    sort_keys=True,
                )
            ),
            response_hash=_hash_value(result.raw_response),
            raw_request=result.raw_request,
            raw_response=result.raw_response,
            merchant_id=merchant_id,
        )

        await self._audit_repo.create(
            merchant_id=merchant_id,
            action="state_transition",
            entity_type="verification_request",
            entity_id=verification.id,
            old_state=old_state.value,
            new_state=result.state.value,
            details=f"order_id={result.order_id}, provider_order_id={result.provider_order_id}",
        )

    async def _record_evidence(
        self,
        verification: VerificationRequest,
        previous_hash: Optional[str],
        request_hash: str,
        response_hash: str,
        raw_request: str,
        raw_response: str,
        merchant_id: str,
    ) -> EvidenceRecordDTO:
        """Create an evidence link in the hash chain."""
        prev = previous_hash if previous_hash is not None else "genesis"
        evidence = Evidence.create(
            verification_id=verification.id,
            previous_chain_hash=prev,
            request_hash=request_hash,
            response_hash=response_hash,
            raw_request=raw_request,
            raw_response=raw_response,
        )
        await self._evidence_repo.create(evidence)

        await self._audit_repo.create(
            merchant_id=merchant_id,
            action="evidence_recorded",
            entity_type="evidence",
            entity_id=evidence.id,
            new_state=verification.state.value,
            details=f"chain_hash={evidence.chain_hash[:16]}...",
        )

        return _evidence_dto(evidence, chain_valid=True)

    async def get_verification(
        self,
        merchant_id: str,
        verification_id: str,
    ) -> GetVerificationResult:
        """Retrieve a verification request with merchant-level tenant isolation."""
        verification = await self._verification_repo.get_by_id(verification_id)
        if verification is None:
            return GetVerificationResult()
        if verification.merchant_id != merchant_id:
            return GetVerificationResult()
        return GetVerificationResult(verification=_dto_from_verification(verification))

    async def get_evidence(
        self,
        merchant_id: str,
        verification_id: str,
    ) -> GetEvidenceResult:
        """Retrieve the evidence chain with read-time integrity verification (P1)."""
        # Verify ownership first
        verification = await self._verification_repo.get_by_id(verification_id)
        if verification is None or verification.merchant_id != merchant_id:
            return GetEvidenceResult()

        records = await self._evidence_repo.get_by_verification_id(verification_id)

        record_dtos: list[EvidenceRecordDTO] = []
        chain_valid = True
        for e in records:
            valid = e.verify_chain_integrity()
            chain_valid = chain_valid and valid
            record_dtos.append(_evidence_dto(e, valid))

        return GetEvidenceResult(
            evidence=EvidenceResponseDTO(
                verification_id=verification_id,
                chain_valid=chain_valid,
                chain_length=len(record_dtos),
                records=record_dtos,
            )
        )
