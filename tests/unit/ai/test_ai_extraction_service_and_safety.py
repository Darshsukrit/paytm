"""Unit tests for AIExtractionService, AIGateway, and financial safety boundaries."""

from __future__ import annotations

import hashlib
import json
import struct
import pytest

from rakshak_verify.api.schemas.ai_extraction import (
    ExtractionFailureCategory,
    ExtractionStatus,
)
from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.services.ai_provider_protocol import (
    AIExtractionProviderProtocol,
    AITimeoutError,
    RawProviderExtraction,
)
from rakshak_verify.domain.services.reconciliation_rules import decide_verification_state
from rakshak_verify.domain.services.storage_adapter import StorageAdapter
from rakshak_verify.domain.value_objects.trust_signal import SignalValidationStatus
from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.config.ai_settings import AISettings
from rakshak_verify.modules.ai_gateway.extraction_service import AIExtractionService
from rakshak_verify.modules.ai_gateway.gateway import AIGateway


def _png(width: int = 400, height: int = 400) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr = struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"
    iend = struct.pack(">I", 0) + b"IEND" + b"\xae\x42\x60\x82"
    return sig + ihdr + iend


class InMemoryStorage(StorageAdapter):
    def __init__(self) -> None:
        self.files: dict[tuple[str, str], tuple[bytes, str]] = {}

    async def upload(self, evidence: Evidence, content: bytes, content_type: str, merchant_id: str) -> str:
        sid = "evfile_1"
        self.files[(merchant_id, sid)] = (content, content_type)
        return sid

    async def download(self, storage_id: str, merchant_id: str) -> tuple[bytes, str]:
        if (merchant_id, storage_id) not in self.files:
            raise FileNotFoundError("Not found")
        return self.files[(merchant_id, storage_id)]

    async def delete(self, storage_id: str, merchant_id: str) -> bool:
        return self.files.pop((merchant_id, storage_id), None) is not None

    async def get_signed_download_url(self, storage_id: str, merchant_id: str, expires_in_seconds: int = 3600) -> str:
        return f"/internal/{storage_id}"

    @property
    def storage_type(self) -> str:
        return "memory"


class StubProvider(AIExtractionProviderProtocol):
    def __init__(self, raw_text: str = "", exc: Exception | None = None) -> None:
        self._raw_text = raw_text
        self._exc = exc

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_version(self) -> str:
        return "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return True

    async def extract_raw(self, content: bytes, mime_type: str, correlation_id: str) -> RawProviderExtraction:
        if self._exc:
            raise self._exc
        return RawProviderExtraction(
            raw_text=self._raw_text,
            provider="gemini",
            model_version="gemini-2.5-flash",
        )


class TestAIExtractionServiceAndFinancialSafety:
    @pytest.mark.asyncio
    async def test_successful_extraction_preserves_sha256_and_untrusted_flag(self) -> None:
        storage = InMemoryStorage()
        png = _png(500, 500)
        storage.files[("m_1", "stor_1")] = (png, "image/png")

        provider = StubProvider(
            raw_text=json.dumps(
                {
                    "utr_reference": "UTR99887766",
                    "amount": "₹500.00",
                    "amount_in_paise": 50000,
                    "currency": "INR",
                    "displayed_timestamp": "2026-12-15T12:00:00Z",
                    "beneficiary_name": "Rakshak Merchant",
                    "is_unreadable": False,
                }
            )
        )
        svc = AIExtractionService(storage, provider, AISettings(gemini_api_key="k"))
        outcome = await svc.extract_from_storage("stor_1", "m_1", "ev_1", case_id="case_1")

        assert outcome.untrusted is True
        assert outcome.metadata.extraction_status == ExtractionStatus.EXTRACTED
        assert outcome.metadata.evidence_sha256 == hashlib.sha256(png).hexdigest()
        assert outcome.metadata.schema_valid is True
        assert outcome.result is not None
        assert outcome.result.claim.amount_in_paise == 50000

        signal = AIGateway.to_trust_signal(outcome)
        assert signal is not None
        assert signal.validation_status == SignalValidationStatus.PENDING

    @pytest.mark.asyncio
    async def test_unsafe_storage_id_rejected(self) -> None:
        svc = AIExtractionService(InMemoryStorage(), StubProvider(), AISettings(gemini_api_key="k"))
        outcome = await svc.extract_from_storage("../etc/passwd", "m_1", "ev_1")
        assert outcome.metadata.extraction_status == ExtractionStatus.UNSUPPORTED_FILE
        assert outcome.result is None

    @pytest.mark.asyncio
    async def test_low_quality_image_rejected_before_provider_call(self) -> None:
        storage = InMemoryStorage()
        storage.files[("m_1", "stor_tiny")] = (_png(20, 20), "image/png")
        svc = AIExtractionService(
            storage,
            StubProvider(exc=AssertionError("Provider should not be called")),
            AISettings(gemini_api_key="k"),
        )
        outcome = await svc.extract_from_storage("stor_tiny", "m_1", "ev_1")
        assert outcome.metadata.extraction_status == ExtractionStatus.LOW_QUALITY
        assert outcome.metadata.failure_category == ExtractionFailureCategory.LOW_QUALITY_IMAGE

    @pytest.mark.asyncio
    async def test_provider_timeout_returns_timeout_status(self) -> None:
        storage = InMemoryStorage()
        storage.files[("m_1", "stor_1")] = (_png(400, 400), "image/png")
        svc = AIExtractionService(
            storage,
            StubProvider(exc=AITimeoutError("timed out")),
            AISettings(gemini_api_key="k"),
        )
        outcome = await svc.extract_from_storage("stor_1", "m_1", "ev_1")
        assert outcome.metadata.extraction_status == ExtractionStatus.TIMEOUT
        assert outcome.result is None

    @pytest.mark.asyncio
    async def test_malformed_model_output_rejected(self) -> None:
        storage = InMemoryStorage()
        storage.files[("m_1", "stor_1")] = (_png(400, 400), "image/png")
        svc = AIExtractionService(
            storage,
            StubProvider(raw_text='{"unexpected_field": "VERIFIED"}'),
            AISettings(gemini_api_key="k"),
        )
        outcome = await svc.extract_from_storage("stor_1", "m_1", "ev_1")
        assert outcome.metadata.extraction_status == ExtractionStatus.MALFORMED
        assert outcome.metadata.schema_valid is False
        assert outcome.result is None

    @pytest.mark.asyncio
    async def test_unreadable_model_flag_discards_hallucinated_fields(self) -> None:
        storage = InMemoryStorage()
        storage.files[("m_1", "stor_1")] = (_png(400, 400), "image/png")
        svc = AIExtractionService(
            storage,
            StubProvider(
                raw_text=json.dumps(
                    {
                        "utr_reference": "UTR_HALLUCINATED",
                        "amount_in_paise": 99900,
                        "is_unreadable": True,
                        "unreadable_reason": "Receipt text is too blurry",
                    }
                )
            ),
            AISettings(gemini_api_key="k"),
        )
        outcome = await svc.extract_from_storage("stor_1", "m_1", "ev_1")
        assert outcome.metadata.extraction_status == ExtractionStatus.LOW_QUALITY
        assert outcome.result is None

    def test_financial_safety_ai_cannot_produce_verified_or_override_provider(self) -> None:
        # Even when a screenshot extracts a valid UTR and amount, provider NOT_FOUND or MISMATCH wins.
        state_nf, _ = decide_verification_state(
            provider_state=VerificationState.NOT_FOUND,
            provider_error_code="NO_RECORD_FOUND",
            provider_error_message="No record",
            has_provider_evidence=True,
            amount_paise=50000,
            merchant_id_on_provider=None,
            merchant_id_on_request="m_1",
            order_status_on_provider=None,
            order_status_on_request="ORD_1",
        )
        assert state_nf == VerificationState.NOT_FOUND

        state_mm, _ = decide_verification_state(
            provider_state=VerificationState.MISMATCH,
            provider_error_code="AMOUNT_MISMATCH",
            provider_error_message="Amount mismatch",
            has_provider_evidence=True,
            amount_paise=50000,
            merchant_id_on_provider="m_1",
            merchant_id_on_request="m_1",
            order_status_on_provider="TXN_1",
            order_status_on_request="ORD_1",
        )
        assert state_mm == VerificationState.MISMATCH
