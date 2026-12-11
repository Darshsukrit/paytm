"""Paytm response → VerificationState mapping.

Maps Paytm's native order status strings to the 7 verification states.
Only /v3/order/status is in scope. No UPI, no Soundbox, no arbitrary
provider data.
"""

from __future__ import annotations

from rakshak_verify.domain.value_objects.verification_state import VerificationState

# Paytm /v3/order/status native status values → VerificationState
PAYTM_STATUS_MAP: dict[str, VerificationState] = {
    "TXN_SUCCESS": VerificationState.VERIFIED,
    "TXN_FAILURE": VerificationState.MISMATCH,
    "PENDING": VerificationState.PENDING,
    "NO_RECORD_FOUND": VerificationState.NOT_FOUND,
    "USER_REQUESTED_REFUND": VerificationState.MISMATCH,
    "REFUND_PENDING": VerificationState.PENDING,
}


def map_paytm_status(status: str) -> VerificationState:
    """Map a Paytm native status string to a VerificationState.

    Unknown statuses map to UNVERIFIABLE — never assume success or
    invent a mapping for an undocumented provider response.
    """
    return PAYTM_STATUS_MAP.get(status, VerificationState.UNVERIFIABLE)
