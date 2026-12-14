"""Application-layer reconciliation service — orchestrates the reconciliation
flow between provider results and verification requests.

This service is an orchestrator only: all financial rules and state-transition
logic live in the domain layer (reconciliation_rules + reconciliation_engine
+ state_machine). The service handles transaction boundaries, dependency
injection, and audit recording.
"""

from __future__ import annotations

import json
import logging
from typing import Optional

from rakshak_verify.application.dto import (
    EvidenceRecordDTO,
    VerifyResponseDTO,
)
from rakshak_verify.application.repositories import (
    AuditRepository,
    EvidenceRepository,
    MerchantRepository,
    VerificationRepository,
)
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.exceptions import (
    ChecksumValidationError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from rakshak_verify.domain.services.paytm_adapter_protocol import (
    PaytmAdapterProtocol,
    PaytmAdapterResult,
    PaytmOrderStatusRequest,
)
from rakshak_verify.domain.services.reconciliation_engine import ReconciliationEngine
from rakshak_verify.domain.value_objects.verification_state import (
    TransitionReasonCode,
    VerificationState,
)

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
        last_transition_reason=v.last_transition_reason.value if v.last_transition_reason else None,
    )


def _evidence_dto(e, chain_valid: bool) -> EvidenceRecordDTO:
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
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ReconciliationService:
    """Orchestrates reconciliation of provider results against verification requests."""

    def __init__(
        self,
        merchant_repo: "MerchantRepository",
        verification_repo: "VerificationRepository",
        evidence_repo: "EvidenceRepository",
        audit_repo: "AuditRepository",
        paytm_adapter: PaytmAdapterProtocol,
    ) -> None:
        self._merchant_repo = merchant_repo
        self._verification_repo = verification_repo
        self._evidence_repo = evidence_repo
        self._audit_repo = audit_repo
        self._paytm = paytm_adapter

    async def reconcile_verification(
        self,
        merchant_id: str,
        verification_id: str,
    ) -> Optional[VerifyResponseDTO]:
        """Reconcile a verification request with the latest provider result.

        Loads the verification request, queries the provider for current order
        status, applies deterministic reconciliation rules, persists the
        resulting state transition and evidence, and returns the updated DTO.

        Returns None if the verification request is not found or the merchant
        does not own it.
        """
        # 1. Load verification with merchant-level tenant isolation
        verification = await self._verification_repo.get_by_id(verification_id)
        if verification is None or verification.merchant_id != merchant_id:
            return None

        # 2. If already in a terminal state, no reconciliation needed
        if verification.is_terminal():
            return _dto_from_verification(verification)

        # 3. Query Paytm provider for current order status
        paytm_request = PaytmOrderStatusRequest(
            order_id=verification.order_id,
            amount_paise=verification.amount.paise,
            merchant_id=merchant_id,
        )

        try:
            result = await self._paytm.query_order_status(paytm_request)
        except ProviderUnavailableError as exc:
            # Map to deterministic state + reason
            reason = self._map_unavailable_to_reason(exc)
            verification = ReconciliationEngine.apply_transition(
                verification,  # type: ignore[arg-type]
                # Build a minimal PaytmAdapterResult for unavailable case
                self._unavailable_result(exc, reason),
            )
        except (ProviderResponseError, ChecksumValidationError) as exc:
            # Map provider response errors to unverifiable state
            reason = (
                TransitionReasonCode.CHECKSUM_VALIDATION_FAILED
                if isinstance(exc, ChecksumValidationError)
                else TransitionReasonCode.PROVIDER_RESPONSE_MALFORMED
            )
            verification = ReconciliationEngine.apply_transition(
                verification,  # type: ignore[arg-type]
                self._malformed_result(exc, reason),
            )
        else:
            # 4. Apply deterministic reconciliation engine
            verification = ReconciliationEngine.apply_transition(verification, result)

        # 5. Persist the updated verification state
        await self._verification_repo.update(verification)

        # 6. Record evidence in the hash chain
        previous_hash = await self._evidence_repo.get_latest_chain_hash(verification.id)
        await self._record_evidence(
            verification,
            previous_hash=previous_hash,
            request_hash=_hash_value(
                json.dumps(
                    {
                        "order_id": (
                            result.order_id if "result" in dir() else verification.order_id
                        ),
                        "amount_paise": (
                            verification.amount.paise if "verification" in dir() else 0
                        ),
                        "merchant_id": merchant_id,
                    },
                    sort_keys=True,
                )
            ),
            response_hash=(
                result.raw_response if "result" in dir() else verification.error_message or ""
            ),
            raw_request=(
                result.raw_request
                if "result" in dir()
                else json.dumps({"order_id": verification.order_id})
            ),
            raw_response=(
                result.raw_response if "result" in dir() else verification.error_message or ""
            ),
            merchant_id=merchant_id,
        )

        # 7. Audit the state transition
        reason_str = reason.value if "reason" in dir() else "unknown"
        await self._audit_repo.create(
            merchant_id=merchant_id,
            action="reconciliation_completed",
            entity_type="verification_request",
            entity_id=verification.id,
            old_state=verification.state.value,  # type: ignore[attr-defined]
            new_state=verification.state.value,  # type: ignore[attr-defined]
            details=f"verification_id={verification.id}, reason={reason_str}",
        )

        return _dto_from_verification(verification)

    def _map_unavailable_to_reason(self, exc: ProviderUnavailableError) -> TransitionReasonCode:
        """Map ProviderUnavailableError to a specific reason code."""
        error_msg = str(exc).lower()
        if "circuit breaker open" in error_msg:
            return TransitionReasonCode.PROVIDER_CIRCUIT_OPEN
        if "timeout" in error_msg or "timed out" in error_msg:
            return TransitionReasonCode.PROVIDER_TIMEOUT
        if "not configured" in error_msg or "credentials" in error_msg:
            return TransitionReasonCode.CREDENTIALS_NOT_CONFIGURED
        return TransitionReasonCode.PROVIDER_UNREACHABLE

    def _unavailable_result(
        self, exc: ProviderUnavailableError, reason: TransitionReasonCode
    ) -> "PaytmAdapterResult":
        """Build a PaytmAdapterResult for provider-unavailable scenarios."""
        from rakshak_verify.domain.services.paytm_adapter_protocol import (
            PaytmAdapterResult,
        )

        return PaytmAdapterResult(
            order_id="",
            state=VerificationState.PROVIDER_UNAVAILABLE,
            provider_order_id=None,
            amount_paise=0,
            error_code="PROVIDER_UNAVAILABLE",
            error_message=str(exc),
            raw_request="",
            raw_response=str(exc),
        )

    def _malformed_result(
        self, exc: ProviderResponseError | ChecksumValidationError, reason: TransitionReasonCode
    ) -> "PaytmAdapterResult":
        """Build a PaytmAdapterResult for malformed provider responses."""
        from rakshak_verify.domain.services.paytm_adapter_protocol import (
            PaytmAdapterResult,
        )

        return PaytmAdapterResult(
            order_id="",
            state=VerificationState.UNVERIFIABLE,
            provider_order_id=None,
            amount_paise=0,
            error_code=getattr(exc, "error_code", "PROVIDER_RESPONSE_MALFORMED"),
            error_message=str(exc),
            raw_request="",
            raw_response=str(exc),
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
    ) -> None:
        """Create an evidence link in the hash chain."""
        prev = previous_hash if previous_hash is not None else "genesis"
        from rakshak_verify.domain.entities.evidence import Evidence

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
