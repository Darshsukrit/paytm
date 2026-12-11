"""Mock Paytm adapter — deterministic by order_id prefix, for CI/tests only.

Never used in production. paytm_adapter_mode=mock selects this adapter.
Implements PaytmAdapterProtocol with predictable results:

- Order IDs starting with "VERIFIED_" → VERIFIED
- Order IDs starting with "MISMATCH_" → MISMATCH
- Order IDs starting with "NOT_FOUND_" → NOT_FOUND
- Order IDs starting with "PENDING_" → PENDING
- Order IDs starting with "UNAVAILABLE_" → raises ProviderUnavailableError
- Anything else → UNVERIFIABLE
"""

from __future__ import annotations

from rakshak_verify.domain.exceptions import ProviderUnavailableError
from rakshak_verify.domain.services.paytm_adapter_protocol import (
    PaytmAdapterProtocol,
    PaytmAdapterResult,
    PaytmOrderStatusRequest,
)
from rakshak_verify.domain.value_objects.verification_state import VerificationState


class MockPaytmAdapter(PaytmAdapterProtocol):
    """Deterministic mock Paytm adapter for CI and local development."""

    def __init__(self) -> None:
        self._call_count = 0

    def is_configured(self) -> bool:
        """Mock adapter always reports configured (it's a test double)."""
        return True

    async def query_order_status(self, request: PaytmOrderStatusRequest) -> PaytmAdapterResult:
        """Return a deterministic result based on order_id prefix."""
        self._call_count += 1
        order_id = request.order_id

        if order_id.startswith("VERIFIED_"):
            state = VerificationState.VERIFIED
            txn_id = f"TXN_{order_id}"
            error_code = None
            error_message = None
        elif order_id.startswith("MISMATCH_"):
            state = VerificationState.MISMATCH
            txn_id = f"TXN_{order_id}"
            error_code = "ORDER_MISMATCH"
            error_message = "Amount mismatch with Paytm record"
        elif order_id.startswith("NOT_FOUND_"):
            state = VerificationState.NOT_FOUND
            txn_id = None
            error_code = "NO_RECORD_FOUND"
            error_message = "No record found for this order"
        elif order_id.startswith("PENDING_"):
            state = VerificationState.PENDING
            txn_id = f"TXN_{order_id}"
            error_code = None
            error_message = None
        elif order_id.startswith("UNAVAILABLE_"):
            raise ProviderUnavailableError("Mock: Paytm provider unavailable for test")
        else:
            state = VerificationState.UNVERIFIABLE
            txn_id = None
            error_code = "UNKNOWN_STATUS"
            error_message = "Unknown Paytm status"

        return PaytmAdapterResult(
            order_id=order_id,
            state=state,
            provider_order_id=txn_id,
            amount_paise=request.amount_paise,
            error_code=error_code,
            error_message=error_message,
            raw_request='{"mock": true}',
            raw_response='{"mock": true, "status": "%s"}' % state.value,
        )
