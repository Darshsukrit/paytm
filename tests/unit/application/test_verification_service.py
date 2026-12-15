"""Application unit tests — VerificationService with mocked dependencies."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from rakshak_verify.application.dto import VerifyRequestDTO
from rakshak_verify.application.services.verification_service import VerificationService
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterResult
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState


def _make_merchant() -> Merchant:
    return Merchant(
        id="merchant_1",
        api_key_lookup="lookup_hash",
        api_key_hash="argon2_hash",
        name="Test Merchant",
        is_active=True,
    )


def _make_service():
    merchant_repo = MagicMock()
    verification_repo = MagicMock()
    evidence_repo = MagicMock()
    audit_repo = MagicMock()
    paytm_adapter = AsyncMock()
    # All repository methods are async in production; use AsyncMock so that
    # `await repo.method()` returns the configured return_value directly.
    merchant_repo.get_by_id = AsyncMock()
    verification_repo.get_by_id = AsyncMock()
    verification_repo.get_by_idempotency_key = AsyncMock()
    verification_repo.create = AsyncMock()
    verification_repo.update = AsyncMock()
    evidence_repo.get_latest_chain_hash = AsyncMock()
    evidence_repo.create = AsyncMock()
    evidence_repo.get_by_verification_id = AsyncMock()
    audit_repo.create = AsyncMock()
    return (
        VerificationService(
            merchant_repo=merchant_repo,
            verification_repo=verification_repo,
            evidence_repo=evidence_repo,
            audit_repo=audit_repo,
            paytm_adapter=paytm_adapter,
        ),
        merchant_repo,
        verification_repo,
        evidence_repo,
        audit_repo,
        paytm_adapter,
    )


class TestCreateVerification:
    @pytest.mark.asyncio
    async def test_successful_verification(self):
        service, m_repo, v_repo, e_repo, a_repo, adapter = _make_service()

        m_repo.get_by_id.return_value = _make_merchant()
        v_repo.get_by_idempotency_key.return_value = None
        v_repo.create.return_value = None

        adapter.query_order_status.return_value = PaytmAdapterResult(
            order_id="order_123",
            state=VerificationState.VERIFIED,
            provider_order_id="txn_456",
            amount_paise=1000,
            error_code=None,
            error_message=None,
            raw_request='{"mock": true}',
            raw_response='{"status": "TXN_SUCCESS"}',
        )

        e_repo.get_latest_chain_hash.return_value = None
        e_repo.create.return_value = None

        result = await service.create_verification(
            merchant_id="merchant_1",
            dto=VerifyRequestDTO(
                order_id="order_123",
                amount_paise=1000,
                idempotency_key="key-1234567890123456",
            ),
        )

        assert result.verification.state == VerificationState.VERIFIED.value
        assert result.state_changed is True
        v_repo.create.assert_called_once()
        adapter.query_order_status.assert_called_once()

    @pytest.mark.asyncio
    async def test_inactive_merchant_raises(self):
        service, m_repo, *_ = _make_service()

        inactive_merchant = Merchant(
            id="merchant_1",
            api_key_lookup="lookup_hash",
            api_key_hash="argon2_hash",
            name="Test Merchant",
            is_active=False,
        )
        m_repo.get_by_id.return_value = inactive_merchant

        with pytest.raises(ValueError, match="inactive"):
            await service.create_verification(
                merchant_id="merchant_1",
                dto=VerifyRequestDTO(
                    order_id="order_123",
                    amount_paise=1000,
                ),
            )

    @pytest.mark.asyncio
    async def test_merchant_not_found_raises(self):
        service, m_repo, *_ = _make_service()

        m_repo.get_by_id.return_value = None

        with pytest.raises(ValueError, match="not found"):
            await service.create_verification(
                merchant_id="unknown",
                dto=VerifyRequestDTO(
                    order_id="order_123",
                    amount_paise=1000,
                ),
            )

    @pytest.mark.asyncio
    async def test_idempotency_returns_existing(self):
        service, m_repo, v_repo, *_ = _make_service()

        m_repo.get_by_id.return_value = _make_merchant()
        existing = MagicMock()
        existing.id = "ver_existing"
        existing.merchant_id = "merchant_1"
        existing.order_id = "order_123"
        existing.callback_url = None
        existing.amount = Money(paise=1000)
        existing.state = VerificationState.VERIFIED
        existing.created_at = None
        existing.updated_at = None
        existing.version = 1
        existing.provider_order_id = None
        existing.error_code = None
        existing.error_message = None
        v_repo.get_by_idempotency_key.return_value = existing

        result = await service.create_verification(
            merchant_id="merchant_1",
            dto=VerifyRequestDTO(
                order_id="order_123",
                amount_paise=1000,
                idempotency_key="key-1234567890123456",
            ),
        )

        assert result.state_changed is False
        v_repo.create.assert_not_called()


class TestGetVerification:
    @pytest.mark.asyncio
    async def test_found(self):
        service, *_ = _make_service()

        mock_verification = MagicMock()
        mock_verification.id = "ver_1"
        mock_verification.merchant_id = "merchant_1"
        mock_verification.order_id = "order_123"
        mock_verification.amount.paise = 1000
        mock_verification.state = VerificationState.VERIFIED
        mock_verification.created_at = None
        mock_verification.updated_at = None
        mock_verification.version = 1
        mock_verification.provider_order_id = None
        mock_verification.error_code = None
        mock_verification.error_message = None

        service._verification_repo.get_by_id.return_value = mock_verification

        result = await service.get_verification("merchant_1", "ver_1")
        assert result.verification is not None
        assert result.verification.verification_id == "ver_1"

    @pytest.mark.asyncio
    async def test_not_found(self):
        service, *_ = _make_service()
        service._verification_repo.get_by_id.return_value = None

        result = await service.get_verification("merchant_1", "ver_none")
        assert result.verification is None

    @pytest.mark.asyncio
    async def test_merchant_isolation(self):
        service, *_ = _make_service()
        service._verification_repo.get_by_id.return_value = None

        result = await service.get_verification("merchant_1", "ver_1")
        assert result.verification is None

    @pytest.mark.asyncio
    async def test_cross_merchant_denied(self):
        service, *_ = _make_service()

        mock_verification = MagicMock()
        mock_verification.id = "ver_1"
        mock_verification.merchant_id = "merchant_2"  # different merchant

        service._verification_repo.get_by_id.return_value = mock_verification

        result = await service.get_verification("merchant_1", "ver_1")
        assert result.verification is None


class TestGetEvidence:
    @pytest.mark.asyncio
    async def test_evidence_chain(self):
        service, *_ = _make_service()

        mock_evidence = MagicMock()
        mock_evidence.verify_chain_integrity.return_value = True
        mock_evidence.id = "ev_1"
        mock_evidence.verification_id = "ver_1"
        mock_evidence.previous_chain_hash = "genesis"
        mock_evidence.request_hash = "req_hash"
        mock_evidence.response_hash = "resp_hash"
        mock_evidence.chain_hash = "chain_hash"
        mock_evidence.created_at = None

        service._evidence_repo.get_by_verification_id.return_value = [mock_evidence]
        service._verification_repo.get_by_id.return_value = MagicMock(merchant_id="merchant_1")

        result = await service.get_evidence("merchant_1", "ver_1")
        assert result.evidence is not None
        assert result.evidence.chain_valid is True
        assert result.evidence.chain_length == 1

    @pytest.mark.asyncio
    async def test_evidence_chain_invalid(self):
        service, *_ = _make_service()

        mock_evidence = MagicMock()
        mock_evidence.verify_chain_integrity.return_value = False
        mock_evidence.id = "ev_1"
        mock_evidence.verification_id = "ver_1"
        mock_evidence.previous_chain_hash = "genesis"
        mock_evidence.request_hash = "req_hash"
        mock_evidence.response_hash = "resp_hash"
        mock_evidence.chain_hash = "bad_hash"
        mock_evidence.created_at = None

        service._evidence_repo.get_by_verification_id.return_value = [mock_evidence]
        service._verification_repo.get_by_id.return_value = MagicMock(merchant_id="merchant_1")

        result = await service.get_evidence("merchant_1", "ver_1")
        assert result.evidence is not None
        assert result.evidence.chain_valid is False
