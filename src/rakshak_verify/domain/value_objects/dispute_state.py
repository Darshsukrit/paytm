"""Legal grievance states and internal reviewer actions."""

from enum import Enum


class DisputeState(str, Enum):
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

    @classmethod
    def is_valid_transition(cls, current: "DisputeState", target: "DisputeState") -> bool:
        return target in _ALLOWED_TRANSITIONS.get(current, set())

    @classmethod
    def is_terminal(cls, state: "DisputeState") -> bool:
        return state == cls.CLOSED


DISPUTE_ACTION_TRANSITIONS = {
    "AWAITING_APPROVAL": {
        "request_information": "AWAITING_APPROVAL",
        "add_information": "AWAITING_APPROVAL",
        "escalate": "ESCALATED",
        "propose": "RESOLUTION_PROPOSED",
        "resolve": "RESOLVED",
    },
    "ESCALATED": {
        "request_information": "ESCALATED",
        "add_information": "ESCALATED",
        "propose": "RESOLUTION_PROPOSED",
        "resolve": "RESOLVED",
        "approve": "RESOLVED",
        "reject": "AWAITING_APPROVAL",
    },
    "RESOLUTION_PROPOSED": {
        "add_information": "RESOLUTION_PROPOSED",
        "approve": "RESOLVED",
        "reject": "AWAITING_APPROVAL",
        "escalate": "ESCALATED",
    },
    "RESOLVED": {"close": "CLOSED"},
    "CLOSED": {},
}
_ALLOWED_TRANSITIONS = {
    "RECEIVED": {"CLASSIFIED"},
    "CLASSIFIED": {"EVIDENCE_RETRIEVED", "AWAITING_APPROVAL", "ESCALATED"},
    "EVIDENCE_RETRIEVED": {"TAT_EVALUATED", "AWAITING_APPROVAL"},
    "TAT_EVALUATED": {"RESOLUTION_PROPOSED"},
    "AUTO_ACTION_ELIGIBLE": {"SUBMITTED", "ESCALATED"},
    "SUBMITTED": {"RESOLVED", "CLOSED", "ESCALATED"},
    **{
        state: set(actions.values()) - {state}
        for state, actions in DISPUTE_ACTION_TRANSITIONS.items()
    },
}

# Valid reason codes per transition (from_state -> to_state -> allowed reason codes)
_VALID_DISPUTE_TRANSITION_REASONS: dict[DisputeState, dict[DisputeState, frozenset[str]]] = {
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
