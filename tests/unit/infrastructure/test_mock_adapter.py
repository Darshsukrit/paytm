"""Infrastructure unit tests — MockPaytmAdapter deterministic behavior."""

import pytest

from rakshak_verify.domain.exceptions import ProviderUnavailableError
from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.adapters.paytm.mock_adapter import MockPaytmAdapter


class TestMockPaytmAdapter:
    def test_is_configured(self):
        adapter = MockPaytmAdapter()
        assert adapter.is_configured() is True

    @pytest.mark.asyncio
    async def test_verified_order(self):
        adapter = MockPaytmAdapter()
        result = await adapter.query_order_status(
            type(
                "Req", (), {"order_id": "VERIFIED_123", "amount_paise": 1000, "merchant_id": "m1"}
            )()
        )
        assert result.state == VerificationState.VERIFIED
        assert result.provider_order_id is not None

    @pytest.mark.asyncio
    async def test_mismatch_order(self):
        adapter = MockPaytmAdapter()
        result = await adapter.query_order_status(
            type(
                "Req", (), {"order_id": "MISMATCH_123", "amount_paise": 1000, "merchant_id": "m1"}
            )()
        )
        assert result.state == VerificationState.MISMATCH

    @pytest.mark.asyncio
    async def test_not_found_order(self):
        adapter = MockPaytmAdapter()
        result = await adapter.query_order_status(
            type(
                "Req", (), {"order_id": "NOT_FOUND_123", "amount_paise": 1000, "merchant_id": "m1"}
            )()
        )
        assert result.state == VerificationState.NOT_FOUND

    @pytest.mark.asyncio
    async def test_pending_order(self):
        adapter = MockPaytmAdapter()
        result = await adapter.query_order_status(
            type(
                "Req", (), {"order_id": "PENDING_123", "amount_paise": 1000, "merchant_id": "m1"}
            )()
        )
        assert result.state == VerificationState.PENDING

    @pytest.mark.asyncio
    async def test_unavailable_order_raises(self):
        adapter = MockPaytmAdapter()
        with pytest.raises(ProviderUnavailableError):
            await adapter.query_order_status(
                type(
                    "Req",
                    (),
                    {"order_id": "UNAVAILABLE_123", "amount_paise": 1000, "merchant_id": "m1"},
                )()
            )

    @pytest.mark.asyncio
    async def test_unknown_order_unverifiable(self):
        adapter = MockPaytmAdapter()
        result = await adapter.query_order_status(
            type(
                "Req", (), {"order_id": "UNKNOWN_123", "amount_paise": 1000, "merchant_id": "m1"}
            )()
        )
        assert result.state == VerificationState.UNVERIFIABLE
