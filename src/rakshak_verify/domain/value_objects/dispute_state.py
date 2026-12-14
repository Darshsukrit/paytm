"""DisputeState — the 12-state dispute case workflow for Resolve grievance intelligence.

States and allowed transitions (enforced at Domain + DB level):

RECEIVED ────► CLASSIFIED ────► EVIDENCE_RETRIEVED ────► TAT_EVALUATED
     │                │                │
     │                │                └──► RESOLUTION_PROPOSED (if eligible)
     │                │
     │                └──► AWAITING_APPROVAL (if evidence not yet retrieved)
     │
     └──► ESCALATED (from any state if unresolved or unauthorized)

RECEIVED ────► CLASSIFIED ────► EVIDENCE_RETRIEVED ────► TAT_EVALUATED
     │                     │
     │                     └──► RESOLUTION_PROPOSED (if eligible for auto-action)
     │
     └──► AWAITING_APPROVAL (always after classification if not immediate)

AWAITING_APPROVAL ────► RESOLUTION_PROPOSED (if proposal generated)
AWAITING_APPROVAL ────► ESCALATED (if human review needed beyond proposal)
RESOLUTION_PROPOSED ────► AUTO_ACTION_ELIGIBLE (if eligible for automatic action)
AUTO_ACTION_ELIGIBLE ────► SUBMITTED (if auto-action submitted)
AUTO_ACTION_ELIGIBLE ────► ESCALATED (if auto-action not possible)
SUBMITTED ────► ESCALATED (if human review required after submission)
SUBMITTED ────► RESOLVED (if human approves resolution)
SUBMITTED ────► CLOSED (if case closed without resolution)
ESCALATED ────► RESOLVED (if escalated review resolves)
ESCALATED ────► CLOSED (if escalation resolves with closure)
RESOLVED ────► CLOSED (final closure)
CLOSED — terminal state (no outgoing transitions allowed)

Each state transition must record: actor, timestamp, and reason.
Unauthorized or ambiguous transitions are rejected.
"""

from __future__ import annotations

from enum import Enum
from typing import FrozenSet


class DisputeState(str, Enum):
    """12-state dispute case workflow states."""

    RECEIVED = "RECEIVED"
    CLASSIFIED = "CLASSIFIED"
    EVIDENCE_RETRIEVED = "EVIDENCE_RETRIEVED"
    TAT_EVALUATED = "TAT_EVALUATED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RESOLUTION_PROPOSED = "RESOLUTION_PROPOSED"
    AUTO_ACTION_ELIGIBLE = "AUTO_ACTION_ELIGIBLE"
    SUBMITTED = "SUBMITTED"
    ESCALATED = "ESCALATED"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"

    # Terminal states — no outgoing transitions allowed
    _TERMINAL_STATES: FrozenSet[DisputeState] = frozenset({
            "RESOLVED",
            "CLOSED",
        })

    # Allowed transitions per state
    _ALLOWED_TRANSITIONS: dict[DisputeState, FrozenSet[DisputeState]] = {
        # RECEIVED can transition to CLASSIFIED (always, after intake)
        RECEIVED: frozenset(
            {
                CLASSIFIED,
            }
        ),
        # CLASSIFIED can transition to EVIDENCE_RETRIEVED or AWAITING_APPROVAL
        CLASSIFIED: frozenset(
            {
                EVIDENCE_RETRIEVED,
                AWAITING_APPROVAL,
            }
        ),
        # EVIDENCE_RETRIEVED can transition to TAT_EVALUATED or AWAITING_APPROVAL
        EVIDENCE_RETRIEVED: frozenset(
            {
                TAT_EVALUATED,
                AWAITING_APPROVAL,
            }
        ),
        # TAT_EVALUATED can transition to RESOLUTION_PROPOSED
        TAT_EVALUATED: frozenset(
            {
                RESOLUTION_PROPOSED,
            }
        ),
        # AWAITING_APPROVAL can transition to RESOLUTION_PROPOSED or ESCALATED
        AWAITING_APPROVAL: frozenset(
            {
                RESOLUTION_PROPOSED,
                ESCALATED,
            }
        ),
        # RESOLUTION_PROPOSED can transition to AUTO_ACTION_ELIGIBLE or ESCALATED
        RESOLUTION_PROPOSED: frozenset(
            {
                AUTO_ACTION_ELIGIBLE,
                ESCALATED,
            }
        ),
        # AUTO_ACTION_ELIGIBLE can transition to SUBMITTED or ESCALATED
        AUTO_ACTION_ELIGIBLE: frozenset(
            {
                SUBMITTED,
                ESCALATED,
            }
        ),
        # SUBMITTED can transition to RESOLVED or CLOSED or ESCALATED
        SUBMITTED: frozenset(
            {
                RESOLVED,
                CLOSED,
                ESCALATED,
            }
        ),
        # ESCALATED can transition to RESOLVED or CLOSED
        ESCALATED: frozenset(
            {
                RESOLVED,
                CLOSED,
            }
        ),
        # RESOLVED and CLOSED are terminal
        # No outgoing transitions defined
    }

    @classmethod
    def is_valid_transition(cls, current: "DisputeState", target: "DisputeState") -> bool:
        """Return True if transitioning from current to target is allowed."""
        return target in cls._ALLOWED_TRANSITIONS.get(current, frozenset())

    @classmethod
    def is_terminal(cls, state: "DisputeState") -> bool:
        return state in cls._TERMINAL_STATES


# Valid reason codes per transition (from_state -> to_state -> allowed reason codes)
_VALID_DISPUTE_TRANSITION_REASONS: dict[
    DisputeState, dict[DisputeState, frozenset[str]]
] = {
    DisputeState.RECEIVED: {
        DisputeState.CLASSIFIED: frozenset(
            {
                "complaint_classified",
                "category_assigned",
            }
        ),
    },
    DisputeState.CLASSIFIED: {
        DisputeState.EVIDENCE_RETRIEVED: frozenset(
            {
                "evidence_retrieved",
                "transaction_identified",
            }
        ),
        DisputeState.AWAITING_APPROVAL: frozenset(
            {
                "awaiting_approval",
                "evidence_pending",
            }
        ),
    },
    DisputeState.EVIDENCE_RETRIEVED: {
        DisputeState.TAT_EVALUATED: frozenset(
            {
                "tat_evaluated",
                "policy_applied",
            }
        ),
        DisputeState.AWAITING_APPROVAL: frozenset(
            {
                "evidence_pending",
                "review_pending",
            }
        ),
    },
    DisputeState.TAT_EVALUATED: {
        DisputeState.RESOLUTION_PROPOSED: frozenset(
            {
                "resolution_proposed",
                "eligible_for_auto_action",
            }
        ),
    },
    DisputeState.AWAITING_APPROVAL: {
        DisputeState.RESOLUTION_PROPOSED: frozenset(
            {
                "resolution_proposed",
                "human_review_needed",
            }
        ),
        DisputeState.ESCALATED: frozenset(
            {
                "escalated",
                "beyond_scope",
            }
        ),
    },
    DisputeState.RESOLUTION_PROPOSED: {
        DisputeState.AUTO_ACTION_ELIGIBLE: frozenset(
            {
                "eligible_for_auto_action",
                "human_review_required",
            }
        ),
        DisputeState.ESCALATED: frozenset(
            {
                "escalated",
                "complex_case",
            }
        ),
    },
    DisputeState.AUTO_ACTION_ELIGIBLE: {
        DisputeState.SUBMITTED: frozenset(
            {
                "auto_action_submitted",
                "within_authorization_scope",
            }
        ),
        DisputeState.ESCALATED: frozenset(
            {
                "escalated",
                "auto_action_not_possible",
            }
        ),
    },
    DisputeState.SUBMITTED: {
        DisputeState.RESOLVED: frozenset(
            {
                "resolved_by_human",
                "approval_granted",
            }
        ),
        DisputeState.CLOSED: frozenset(
            {
                "closed_no_resolution",
                "withdrawn_by_customer",
            }
        ),
        DisputeState.ESCALATED: frozenset(
            {
                "escalated_again",
                "new_evidence_available",
            }
        ),
    },
    DisputeState.ESCALATED: {
        DisputeState.RESOLVED: frozenset(
            {
                "escalated_review_resolved",
                "approval_granted",
            }
        ),
        DisputeState.CLOSED: frozenset(
            {
                "escalation_closed",
                "resolved_with_closure",
            }
        ),
    },
    DisputeState.RESOLVED: {},
    DisputeState.CLOSED: {},
}


def get_valid_dispute_transition_reasons(
    current: DisputeState, target: DisputeState
) -> frozenset[str]:
    """Return the set of valid reason codes for a given transition."""
    return _VALID_DISPUTE_TRANSITION_REASONS.get(current, {}).get(target, frozenset())


def is_valid_dispute_transition_reason(
    current: DisputeState, target: DisputeState, reason: str
) -> bool:
    """Check if a reason code is valid for the given transition."""
    return reason in get_valid_dispute_transition_reasons(current, target)