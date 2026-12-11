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


# Terminal states — no outgoing transitions allowed
_TERMINAL_STATES: frozenset[VerificationState] = frozenset(
    {
        VerificationState.VERIFIED,
        VerificationState.MISMATCH,
        VerificationState.NOT_FOUND,
    }
)

# Allowed transitions per state
_ALLOWED_TRANSITIONS: dict[VerificationState, frozenset[VerificationState]] = {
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
