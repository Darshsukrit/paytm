"""AI Gateway — clean entry point for Developer 02's AI extraction module."""

from __future__ import annotations

from typing import Optional

from rakshak_verify.api.schemas.ai_extraction import ExtractionOutcome
from rakshak_verify.domain.services.signal_normalizer import SignalNormalizer
from rakshak_verify.domain.services.storage_adapter import StorageAdapter
from rakshak_verify.domain.value_objects.trust_signal import TrustSignal
from rakshak_verify.infrastructure.config.ai_settings import AISettings
from rakshak_verify.modules.ai_gateway.extraction_service import AIExtractionService
from rakshak_verify.modules.ai_gateway.gemini_adapter import GeminiAdapter


class AIGateway:
    """Thin facade wiring AISettings, GeminiAdapter, and AIExtractionService."""

    def __init__(
        self,
        storage: StorageAdapter,
        settings: Optional[AISettings] = None,
        adapter: Optional[GeminiAdapter] = None,
    ) -> None:
        self._settings = settings or AISettings.from_environ()
        self._adapter = adapter or GeminiAdapter(self._settings)
        self._service = AIExtractionService(
            storage=storage,
            provider=self._adapter,
            settings=self._settings,
        )

    async def extract_case_evidence(
        self,
        storage_id: str,
        merchant_id: str,
        evidence_id: str,
        case_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> ExtractionOutcome:
        """Run validated extraction for a merchant-owned evidence object."""
        return await self._service.extract_from_storage(
            storage_id=storage_id,
            merchant_id=merchant_id,
            evidence_id=evidence_id,
            case_id=case_id,
            correlation_id=correlation_id,
        )

    async def aclose(self) -> None:
        """Close underlying provider HTTP client."""
        await self._adapter.aclose()

    @staticmethod
    def to_trust_signal(outcome: ExtractionOutcome) -> Optional[TrustSignal]:
        """Convert validated untrusted extraction output into a PENDING TrustSignal."""
        if outcome.result is None:
            return None
        return SignalNormalizer.from_ai_extraction(
            extraction_result=outcome.result,
            evidence_id=outcome.metadata.evidence_id,
        )
