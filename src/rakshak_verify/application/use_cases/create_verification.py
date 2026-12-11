"""CreateVerification use case — entry point for POST /v1/verify."""

from __future__ import annotations

from rakshak_verify.application.dto import (
    CreateVerificationResult,
    VerifyRequestDTO,
)
from rakshak_verify.application.services.verification_service import VerificationService


class CreateVerification:
    def __init__(self, service: VerificationService) -> None:
        self._service = service

    async def execute(
        self,
        merchant_id: str,
        order_id: str,
        amount_paise: int,
        callback_url: str | None = None,
        idempotency_key: str | None = None,
    ) -> CreateVerificationResult:
        dto = VerifyRequestDTO(
            order_id=order_id,
            amount_paise=amount_paise,
            callback_url=callback_url,
            idempotency_key=idempotency_key,
        )
        return await self._service.create_verification(merchant_id, dto)
