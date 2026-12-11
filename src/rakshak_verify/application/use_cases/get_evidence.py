"""GetEvidence use case — entry point for GET /v1/verify/{id}/evidence."""

from __future__ import annotations

from rakshak_verify.application.dto import GetEvidenceResult
from rakshak_verify.application.services.evidence_service import EvidenceService


class GetEvidence:
    def __init__(self, service: EvidenceService) -> None:
        self._service = service

    async def execute(self, merchant_id: str, verification_id: str) -> GetEvidenceResult:
        # EvidenceService doesn't enforce merchant isolation — the API layer
        # (or caller) must verify ownership before calling. We keep this
        # use case thin; ownership is checked in the route handler.
        result = await self._service.get_chain(verification_id)
        if result is None:
            return GetEvidenceResult()
        return GetEvidenceResult(evidence=result)
