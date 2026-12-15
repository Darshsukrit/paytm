"""Paytm adapter protocol — domain-layer port interface.

The application layer depends on this abstraction, not on any concrete
Paytm implementation. Implementations live in the infrastructure layer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from rakshak_verify.domain.value_objects.verification_state import VerificationState


@dataclass(frozen=True, slots=True)
class PaytmOrderStatusRequest:
    """Request to Paytm /v3/order/status."""

    order_id: str
    amount_paise: int
    merchant_id: str


@dataclass(frozen=True, slots=True)
class PaytmOrderStatusResponse:
    """Response from Paytm /v3/order/status."""

    order_id: str
    status: str  # Paytm's native status string
    amount_paise: int
    transaction_id: Optional[str]
    response_timestamp: str
    raw_response: str
    checksum: str


@dataclass(frozen=True, slots=True)
class PaytmAdapterResult:
    """Adapted result — domain-agnostic, mapped from Paytm response."""

    order_id: str
    state: VerificationState
    provider_order_id: Optional[str]
    amount_paise: int | None
    error_code: Optional[str]
    error_message: Optional[str]
    raw_request: str
    raw_response: str


class PaytmAdapterProtocol(ABC):
    """Port for Paytm payment-provider integration.

    Only /v3/order/status is in scope. No UPI, no Soundbox, no arbitrary
    provider data. If credentials are unavailable, the adapter reports
    that live integration is not configured — it never falls back to mock
    data in production.
    """

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if live Paytm credentials are configured."""

    @abstractmethod
    async def query_order_status(self, request: PaytmOrderStatusRequest) -> PaytmAdapterResult:
        """Query Paytm /v3/order/status and return a domain result.

        Raises ProviderUnavailableError if the provider cannot be reached.
        Raises ProviderResponseError if the response is malformed.
        Raises ChecksumValidationError if the checksum fails.
        """
        ...
