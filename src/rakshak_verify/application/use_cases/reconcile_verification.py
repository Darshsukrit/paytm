"""Application use case — reconcile a verification request with provider.

This use case encapsulates the reconciliation workflow: load verification,
query provider, apply deterministic rules, persist state transition, record
evidence, and return the updated verification DTO. All financial rules are
in the domain layer; this use case is purely orchestration.
"""

from __future__ import annotations

from typing import Optional

from rakshak_verify.application.dto import VerifyResponseDTO
from rakshak_verify.application.repositories import (
    AuditRepository,
    EvidenceRepository,
    MerchantRepository,
    VerificationRepository,
)
from rakshak_verify.application.services.reconciliation_service import (
    ReconciliationService,
)


class ReconcileVerificationUseCase:
    """Use case: reconcile a verification request with the provider.

    Responsibilities:
    - Load verification request with merchant-level tenant isolation
    - Query the provider for current order status
    - Apply deterministic reconciliation rules (never AI confidence)
    - Persist the resulting state transition
    - Record evidence in the SHA-256 hash chain
    - Audit the reconciliation event
    - Return the updated verification DTO

    Invariants:
    - A payment may be marked VERIFIED only after authoritative provider
      evidence has been successfully validated and reconciled.
    - AI confidence never overrides the deterministic decision.
    - Timeout is never mapped to NOT_FOUND.
    - Unknown provider status is never mapped to VERIFIED.
    """

    def __init__(
        self,
        verification_repo: VerificationRepository,
        merchant_repo: MerchantRepository,
        evidence_repo: EvidenceRepository,
        audit_repo: AuditRepository,
        reconciliation_service: ReconciliationService,
    ) -> None:
        self._verification_repo = verification_repo
        self._merchant_repo = merchant_repo
        self._evidence_repo = evidence_repo
        self._audit_repo = audit_repo
        self._reconciliation_service = reconciliation_service

    async def execute(
        self,
        merchant_id: str,
        verification_id: str,
    ) -> Optional[VerifyResponseDTO]:
        """Execute the reconciliation use case.

        Args:
            merchant_id: The merchant owning the verification request.
            verification_id: The verification request ID to reconcile.

        Returns:
            Updated VerifyResponseDTO, or None if the verification request
            is not found or the merchant does not own it.
        """
        # Load verification with tenant isolation
        verification = await self._verification_repo.get_by_id(verification_id)
        if verification is None:
            return None
        if verification.merchant_id != merchant_id:
            return None

        # Execute reconciliation through the service
        result = await self._reconciliation_service.reconcile_verification(
            merchant_id=merchant_id,
            verification_id=verification_id,
        )

        return result
