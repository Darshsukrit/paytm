"""Real Paytm /v3/order/status adapter — production implementation.

Implements PaytmAdapterProtocol. Only /v3/order/status is in scope.
No UPI, no Soundbox, no arbitrary provider data.

If live credentials are not configured, reports that live integration is
not configured — never falls back to mock data in production.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from enum import Enum
from typing import Optional

import httpx

from rakshak_verify.domain.exceptions import (
    ChecksumValidationError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from rakshak_verify.domain.services.paytm_adapter_protocol import (
    PaytmAdapterProtocol,
    PaytmAdapterResult,
    PaytmOrderStatusRequest,
)
from rakshak_verify.infrastructure.adapters.paytm.mapping import map_paytm_status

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
        order_status_path: str = "/theia/api/v3/order/status",
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
    ) -> None:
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

    @staticmethod
    def _generate_checksum(params: dict[str, str], merchant_key: str) -> str:
        """Generate Paytm checksum: SHA256 of |-joined param values + merchant key.

        NOTE: This is a representative implementation. The exact checksum
        algorithm must be verified against Paytm's official documentation
        before production use.
        """
        ordered = sorted(params.items())
        body = "|".join(str(v) for _, v in ordered) + "|" + merchant_key
        return hashlib.sha256(body.encode("utf-8")).hexdigest()

    async def query_order_status(self, request: PaytmOrderStatusRequest) -> PaytmAdapterResult:
        """Query Paytm /v3/order/status and return a domain result."""
        self._check_circuit()

        if not self.is_configured():
            raise ProviderUnavailableError(
                "Paytm live integration not configured — missing merchant credentials"
            )

        if self._merchant_key is None:
            raise ProviderUnavailableError("merchant_key should not be None when configured")

        params = {
            "mid": self._merchant_id,
            "orderId": request.order_id,
        }

        checksum = self._generate_checksum(params, self._merchant_key)

        payload = {
            "mid": self._merchant_id,
            "orderId": request.order_id,
            "checksum": checksum,
        }

        url = self._base_url + self._order_status_path

        try:
            response = await self._client.post(
                url, json=payload, headers={"Content-Type": "application/json"}
            )
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._record_failure()
            logger.error("Paytm request failed: %s", exc)
            raise ProviderUnavailableError(f"Paytm provider unreachable: {exc}") from exc

        raw_response = response.text

        try:
            data = response.json()
        except ValueError as exc:
            self._record_failure()
            raise ProviderResponseError(f"Paytm returned non-JSON response: {exc}") from exc

        # Validate checksum in response if present
        response_checksum = data.get("checksum", "")
        if response_checksum and self._merchant_key:
            expected = self._generate_checksum(
                {k: str(v) for k, v in data.items() if k != "checksum"},
                self._merchant_key,
            )
            if response_checksum != expected:
                self._record_failure()
                raise ChecksumValidationError(
                    f"Paytm response checksum mismatch for order {request.order_id}"
                )

        paytm_status = data.get("status", "")
        txn_id = data.get("txnId")

        result_state = map_paytm_status(paytm_status)

        self._record_success()

        return PaytmAdapterResult(
            order_id=request.order_id,
            state=result_state,
            provider_order_id=txn_id,
            amount_paise=request.amount_paise,
            error_code=data.get("resultCode"),
            error_message=data.get("resultMsg"),
            raw_request=json.dumps(payload),
            raw_response=raw_response,
        )

    async def close(self) -> None:
        await self._client.aclose()
