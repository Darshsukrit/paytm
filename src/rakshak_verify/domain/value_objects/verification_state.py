"""VerificationState — the 7 explicit verification states.

States and allowed transitions (enforced at Domain + DB level):

PENDING  ──► VERIFIED (terminal)
    ├──► MISMATCH (terminal)
    ├──► NOT_FOUND (terminal)
    ├──► POSSIBLE_DUPLICATE ──► VERIFIED/MISMATCH/NOT_FOUND/UNVERIFIABLE
    ├──► UNVERIFIABLE ────────► VERIFIED/MISMATCH/NOT_FOUND
    └──► PROVIDER_UNAVAILABLE ─► PENDING/VERIFIED/MISMATCH/NOT_FOUND/UNVERIFIABLE
"""

from __future__ import annotations

from enum import Enum
from typing import FrozenSet


class VerificationState(str, Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    MISMATCH = "MISMATCH"
    NOT_FOUND = "NOT_FOUND"
    POSSIBLE_DUPLICATE = "POSSIBLE_DUPLICATE"
    UNVERIFIABLE = "UNVERIFIABLE"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"

    @classmethod
    def is_valid_transition(cls, current: "VerificationState", target: "VerificationState") -> bool:
        """Return True if transitioning from current to target is allowed."""
        return target in _ALLOWED_TRANSITIONS.get(current, frozenset())

    @classmethod
    def is_terminal(cls, state: "VerificationState") -> bool:
        return state in _TERMINAL_STATES


class TransitionReasonCode(str, Enum):
    """Machine-readable reason codes for state transitions."""

    # VERIFIED reasons
    PROVIDER_CONFIRMED_SUCCESS = "PROVIDER_CONFIRMED_SUCCESS"
    RECONCILIATION_MATCH = "RECONCILIATION_MATCH"

    # MISMATCH reasons
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    MERCHANT_MISMATCH = "MERCHANT_MISMATCH"
    STATUS_MISMATCH = "STATUS_MISMATCH"
    REFUND_DETECTED = "REFUND_DETECTED"

    # NOT_FOUND reasons
    PROVIDER_NO_RECORD = "PROVIDER_NO_RECORD"
    LOOKUP_EXHAUSTED = "LOOKUP_EXHAUSTED"

    # POSSIBLE_DUPLICATE reasons
    DUPLICATE_PROVIDER_REFERENCE = "DUPLICATE_PROVIDER_REFERENCE"
    DUPLICATE_VERIFICATION_SESSION = "DUPLICATE_VERIFICATION_SESSION"
    DUPLICATE_IDEMPOTENCY_KEY = "DUPLICATE_IDEMPOTENCY_KEY"

    # UNVERIFIABLE reasons
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    INCONSISTENT_EVIDENCE = "INCONSISTENT_EVIDENCE"
    PROVIDER_RESPONSE_MALFORMED = "PROVIDER_RESPONSE_MALFORMED"
    CHECKSUM_VALIDATION_FAILED = "CHECKSUM_VALIDATION_FAILED"
    UNKNOWN_PROVIDER_STATUS = "UNKNOWN_PROVIDER_STATUS"

    # PROVIDER_UNAVAILABLE reasons
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_UNREACHABLE = "PROVIDER_UNREACHABLE"
    PROVIDER_CIRCUIT_OPEN = "PROVIDER_CIRCUIT_OPEN"
    CREDENTIALS_NOT_CONFIGURED = "CREDENTIALS_NOT_CONFIGURED"

    # PENDING reasons (from PROVIDER_UNAVAILABLE or initial)
    AWAITING_PROVIDER_RESPONSE = "AWAITING_PROVIDER_RESPONSE"
    PROVIDER_REPORTED_PENDING = "PROVIDER_REPORTED_PENDING"
    RETRY_AFTER_UNAVAILABLE = "RETRY_AFTER_UNAVAILABLE"


# Terminal states — no outgoing transitions allowed
_TERMINAL_STATES: frozenset[VerificationState] = frozenset(
    {
        VerificationState.VERIFIED,
        VerificationState.MISMATCH,
        VerificationState.NOT_FOUND,
    }
)

# Allowed transitions per state
_ALLOWED_TRANSITIONS: dict[VerificationState, FrozenSet[VerificationState]] = {
    VerificationState.PENDING: frozenset(
        {
            VerificationState.VERIFIED,
            VerificationState.MISMATCH,
            VerificationState.NOT_FOUND,
            VerificationState.POSSIBLE_DUPLICATE,
            VerificationState.UNVERIFIABLE,
            VerificationState.PROVIDER_UNAVAILABLE,
        }
    ),
    VerificationState.VERIFIED: frozenset(),  # terminal
    VerificationState.MISMATCH: frozenset(),  # terminal
    VerificationState.NOT_FOUND: frozenset(),  # terminal
    VerificationState.POSSIBLE_DUPLICATE: frozenset(
        {
            VerificationState.VERIFIED,
            VerificationState.MISMATCH,
            VerificationState.NOT_FOUND,
            VerificationState.UNVERIFIABLE,
        }
    ),
    VerificationState.UNVERIFIABLE: frozenset(
        {
            VerificationState.VERIFIED,
            VerificationState.MISMATCH,
            VerificationState.NOT_FOUND,
        }
    ),
    VerificationState.PROVIDER_UNAVAILABLE: frozenset(
        {
            VerificationState.PENDING,
            VerificationState.VERIFIED,
            VerificationState.MISMATCH,
            VerificationState.NOT_FOUND,
            VerificationState.UNVERIFIABLE,
        }
    ),
}

# Valid reason codes per transition (from_state -> to_state -> allowed reason codes)
_VALID_TRANSITION_REASONS: dict[
    VerificationState, dict[VerificationState, FrozenSet[TransitionReasonCode]]
] = {
    VerificationState.PENDING: {
        VerificationState.VERIFIED: frozenset(
            {
                TransitionReasonCode.PROVIDER_CONFIRMED_SUCCESS,
                TransitionReasonCode.RECONCILIATION_MATCH,
            }
        ),
        VerificationState.MISMATCH: frozenset(
            {
                TransitionReasonCode.AMOUNT_MISMATCH,
                TransitionReasonCode.MERCHANT_MISMATCH,
                TransitionReasonCode.STATUS_MISMATCH,
                TransitionReasonCode.REFUND_DETECTED,
            }
        ),
        VerificationState.NOT_FOUND: frozenset(
            {
                TransitionReasonCode.PROVIDER_NO_RECORD,
                TransitionReasonCode.LOOKUP_EXHAUSTED,
            }
        ),
        VerificationState.POSSIBLE_DUPLICATE: frozenset(
            {
                TransitionReasonCode.DUPLICATE_PROVIDER_REFERENCE,
                TransitionReasonCode.DUPLICATE_VERIFICATION_SESSION,
                TransitionReasonCode.DUPLICATE_IDEMPOTENCY_KEY,
            }
        ),
        VerificationState.UNVERIFIABLE: frozenset(
            {
                TransitionReasonCode.INSUFFICIENT_EVIDENCE,
                TransitionReasonCode.INCONSISTENT_EVIDENCE,
                TransitionReasonCode.PROVIDER_RESPONSE_MALFORMED,
                TransitionReasonCode.CHECKSUM_VALIDATION_FAILED,
                TransitionReasonCode.UNKNOWN_PROVIDER_STATUS,
            }
        ),
        VerificationState.PROVIDER_UNAVAILABLE: frozenset(
            {
                TransitionReasonCode.PROVIDER_TIMEOUT,
                TransitionReasonCode.PROVIDER_UNREACHABLE,
                TransitionReasonCode.PROVIDER_CIRCUIT_OPEN,
                TransitionReasonCode.CREDENTIALS_NOT_CONFIGURED,
            }
        ),
    },
    VerificationState.POSSIBLE_DUPLICATE: {
        VerificationState.VERIFIED: frozenset(
            {
                TransitionReasonCode.PROVIDER_CONFIRMED_SUCCESS,
                TransitionReasonCode.RECONCILIATION_MATCH,
            }
        ),
        VerificationState.MISMATCH: frozenset(
            {
                TransitionReasonCode.AMOUNT_MISMATCH,
                TransitionReasonCode.MERCHANT_MISMATCH,
                TransitionReasonCode.STATUS_MISMATCH,
                TransitionReasonCode.REFUND_DETECTED,
            }
        ),
        VerificationState.NOT_FOUND: frozenset(
            {
                TransitionReasonCode.PROVIDER_NO_RECORD,
                TransitionReasonCode.LOOKUP_EXHAUSTED,
            }
        ),
        VerificationState.UNVERIFIABLE: frozenset(
            {
                TransitionReasonCode.INSUFFICIENT_EVIDENCE,
                TransitionReasonCode.INCONSISTENT_EVIDENCE,
                TransitionReasonCode.PROVIDER_RESPONSE_MALFORMED,
                TransitionReasonCode.CHECKSUM_VALIDATION_FAILED,
                TransitionReasonCode.UNKNOWN_PROVIDER_STATUS,
            }
        ),
    },
    VerificationState.UNVERIFIABLE: {
        VerificationState.VERIFIED: frozenset(
            {
                TransitionReasonCode.PROVIDER_CONFIRMED_SUCCESS,
                TransitionReasonCode.RECONCILIATION_MATCH,
            }
        ),
        VerificationState.MISMATCH: frozenset(
            {
                TransitionReasonCode.AMOUNT_MISMATCH,
                TransitionReasonCode.MERCHANT_MISMATCH,
                TransitionReasonCode.STATUS_MISMATCH,
                TransitionReasonCode.REFUND_DETECTED,
            }
        ),
        VerificationState.NOT_FOUND: frozenset(
            {
                TransitionReasonCode.PROVIDER_NO_RECORD,
                TransitionReasonCode.LOOKUP_EXHAUSTED,
            }
        ),
    },
    VerificationState.PROVIDER_UNAVAILABLE: {
        VerificationState.PENDING: frozenset(
            {
                TransitionReasonCode.AWAITING_PROVIDER_RESPONSE,
                TransitionReasonCode.RETRY_AFTER_UNAVAILABLE,
            }
        ),
        VerificationState.VERIFIED: frozenset(
            {
                TransitionReasonCode.PROVIDER_CONFIRMED_SUCCESS,
                TransitionReasonCode.RECONCILIATION_MATCH,
            }
        ),
        VerificationState.MISMATCH: frozenset(
            {
                TransitionReasonCode.AMOUNT_MISMATCH,
                TransitionReasonCode.MERCHANT_MISMATCH,
                TransitionReasonCode.STATUS_MISMATCH,
                TransitionReasonCode.REFUND_DETECTED,
            }
        ),
        VerificationState.NOT_FOUND: frozenset(
            {
                TransitionReasonCode.PROVIDER_NO_RECORD,
                TransitionReasonCode.LOOKUP_EXHAUSTED,
            }
        ),
        VerificationState.UNVERIFIABLE: frozenset(
            {
                TransitionReasonCode.INSUFFICIENT_EVIDENCE,
                TransitionReasonCode.INCONSISTENT_EVIDENCE,
                TransitionReasonCode.PROVIDER_RESPONSE_MALFORMED,
                TransitionReasonCode.CHECKSUM_VALIDATION_FAILED,
                TransitionReasonCode.UNKNOWN_PROVIDER_STATUS,
            }
        ),
    },
    # Terminal states have no valid outgoing transitions
    VerificationState.VERIFIED: {},
    VerificationState.MISMATCH: {},
    VerificationState.NOT_FOUND: {},
}


def get_valid_transition_reasons(
    current: VerificationState, target: VerificationState
) -> FrozenSet[TransitionReasonCode]:
    """Return the set of valid reason codes for a given transition."""
    return _VALID_TRANSITION_REASONS.get(current, {}).get(target, frozenset())


def is_valid_transition_reason(
    current: VerificationState, target: VerificationState, reason: TransitionReasonCode
) -> bool:
    """Check if a reason code is valid for the given transition."""
    return reason in get_valid_transition_reasons(current, target)
