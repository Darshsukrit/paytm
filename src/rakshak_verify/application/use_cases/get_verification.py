"""GetVerification use case — entry point for GET /v1/verify/{id}."""

from __future__ import annotations

from rakshak_verify.application.dto import GetVerificationResult
from rakshak_verify.application.services.verification_service import VerificationService


class GetVerification:
    def __init__(self, service: VerificationService) -> None:
        self._service = service

    async def execute(self, merchant_id: str, verification_id: str) -> GetVerificationResult:
        return await self._service.get_verification(merchant_id, verification_id)
