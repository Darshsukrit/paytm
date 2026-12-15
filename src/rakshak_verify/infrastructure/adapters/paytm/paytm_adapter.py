"""Real Paytm /v3/order/status adapter — production implementation.

Implements PaytmAdapterProtocol. Only /v3/order/status is in scope.
No UPI, no Soundbox, no arbitrary provider data.

If live credentials are not configured, reports that live integration is
not configured — never falls back to mock data in production.
"""

from __future__ import annotations

import json
import logging
import time
from enum import Enum
from typing import Optional

import httpx
import paytmchecksum as PaytmChecksum

from rakshak_verify.domain.exceptions import (
    ProviderResponseError,
    ProviderUnavailableError,
)
from rakshak_verify.domain.services.paytm_adapter_protocol import (
    PaytmAdapterProtocol,
    PaytmAdapterResult,
    PaytmOrderStatusRequest,
)
from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.adapters.paytm.mapping import map_paytm_status
from rakshak_verify.infrastructure.adapters.paytm.signatures import amount_to_paise, signed_body

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class PaytmAdapter(PaytmAdapterProtocol):
    """Real Paytm /v3/order/status adapter with circuit breaker."""

    def __init__(
        self,
        merchant_id: str,
        merchant_key: str | None,
        base_url: str = "https://securegw.paytm.in",
        order_status_path: str = "/v3/order/status",
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        tenant_id: str | None = None,
    ) -> None:
        self._tenant_id = tenant_id
        self._merchant_id = merchant_id
        self._merchant_key = merchant_key
        self._base_url = base_url
        self._order_status_path = order_status_path
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout

        self._circuit_state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(10.0))

    def is_configured(self) -> bool:
        """Return True if live Paytm credentials are configured."""
        return bool(self._merchant_id and self._merchant_key)

    def _check_circuit(self) -> None:
        """Enforce circuit breaker state. Raises ProviderUnavailableError if OPEN."""
        if self._circuit_state == CircuitState.OPEN:
            if self._last_failure_time is not None:
                elapsed = time.monotonic() - self._last_failure_time
                if elapsed >= self._recovery_timeout:
                    self._circuit_state = CircuitState.HALF_OPEN
                else:
                    raise ProviderUnavailableError(
                        "Circuit breaker OPEN — Paytm provider temporarily unavailable"
                    )
            else:
                raise ProviderUnavailableError(
                    "Circuit breaker OPEN — Paytm provider temporarily unavailable"
                )

    def _record_success(self) -> None:
        self._failure_count = 0
        self._circuit_state = CircuitState.CLOSED

    def _record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if self._failure_count >= self._failure_threshold:
            self._circuit_state = CircuitState.OPEN
        else:
            self._circuit_state = CircuitState.CLOSED

    async def aclose(self) -> None:
        await self._client.aclose()

    async def query_order_status(self, request: PaytmOrderStatusRequest) -> PaytmAdapterResult:
        self._check_circuit()
        if (
            not self.is_configured()
            or not self._merchant_key
            or not self._tenant_id
            or request.merchant_id != self._tenant_id
        ):
            raise ProviderUnavailableError("Paytm credentials not configured for this merchant")
        body = json.dumps(
            {"mid": self._merchant_id, "orderId": request.order_id}, separators=(",", ":")
        )
        signature = PaytmChecksum.generateSignature(body, self._merchant_key)
        payload = '{"body":' + body + ',"head":' + json.dumps({"signature": signature}) + "}"
        try:
            response = await self._client.post(
                self._base_url + self._order_status_path,
                content=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            self._record_failure()
            raise ProviderUnavailableError("Paytm request timed out") from exc
        except httpx.HTTPError as exc:
            self._record_failure()
            raise ProviderUnavailableError("Paytm provider unreachable") from exc
        if len(response.content) > 1024 * 1024:
            raise ProviderResponseError("Provider response exceeds size limit")
        data = signed_body(response.text, self._merchant_key)
        info = data.get("resultInfo")
        if not isinstance(info, dict) or not isinstance(info.get("resultStatus"), str):
            raise ProviderResponseError("Missing provider result status")
        state = map_paytm_status(info["resultStatus"])
        code = info.get("resultCode")
        if code in {"501", "335"}:
            raise ProviderUnavailableError("Paytm provider unavailable or credentials invalid")
        error_code = None
        provider_order = data.get("orderId")
        mid = data.get("mid")
        amount = None
        transaction_id = data.get("txnId")
        if state != VerificationState.NOT_FOUND:
            if not isinstance(provider_order, str) or not isinstance(mid, str):
                raise ProviderResponseError("Missing provider order or merchant")
            if mid != self._merchant_id:
                state, error_code = VerificationState.MISMATCH, "MERCHANT_MISMATCH"
            elif provider_order != request.order_id:
                state, error_code = VerificationState.MISMATCH, "ORDER_MISMATCH"
        elif (mid is not None and mid != self._merchant_id) or (
            provider_order is not None and provider_order != request.order_id
        ):
            raise ProviderResponseError("Provider lookup scope mismatch")
        if data.get("txnAmount") is not None:
            amount = amount_to_paise(data["txnAmount"])
        if state == VerificationState.VERIFIED:
            if amount is None or not isinstance(transaction_id, str) or not transaction_id:
                raise ProviderResponseError("Missing provider amount or transaction")
            if data.get("baseCurrency", "INR") != "INR":
                raise ProviderResponseError("Unsupported provider currency")
            if amount != request.amount_paise:
                state, error_code = VerificationState.MISMATCH, "AMOUNT_MISMATCH"
            if data.get("refundAmt") is not None and amount_to_paise(data["refundAmt"]) > 0:
                state, error_code = VerificationState.MISMATCH, "REFUND_DETECTED"
        self._record_success()
        # Store the unsigned request body; signatures and keys never enter audit evidence.
        return PaytmAdapterResult(
            order_id=provider_order or request.order_id,
            state=state,
            provider_order_id=transaction_id if isinstance(transaction_id, str) else None,
            amount_paise=amount,
            error_code=error_code,
            error_message="Provider data does not match the case" if error_code else None,
            raw_request=body,
            raw_response=response.text,
        )
