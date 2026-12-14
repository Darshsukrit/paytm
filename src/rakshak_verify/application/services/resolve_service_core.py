"""Resolve core service — internal helper functions for grievance intelligence workflow.

Contains internal helper functions used by the Resolve application service.
These are not API-facing; they are orchestration helpers.
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Optional


def _compute_tat_deadline(tat_start: datetime, transaction_classification: str) -> datetime:
    """Compute RBI-mandated TAT deadline for a dispute case.

    TAT (Turnaround Time) start condition: when case was CLASSIFIED.
    Effective dates and calendar calculations must follow official RBI guidelines.

    RBI TAT guidelines (reference only — verify official source before deploying):
    - Pending transaction resolution: 7 working days from TAT start
    - Evidence retrieval: 5 working days from TAT start
    - Policy evaluation: 10 working days from TAT start
    - Resolution proposal: 15 working days from TAT start
    - Escalation resolution: 30 calendar days from TAT start

    Never place regulatory rules directly inside LLM prompts (Phase 2 §8).
    Before introducing a regulatory rule: Verify its applicable official source,
    Verify the rule identifier, Verify effective dates, Verify applicable transaction
    type, Verify responsible entity, Verify TAT start condition, Verify applicable
    calendar calculation, Verify compensation conditions, Verify escalation
    requirements.

    Args:
        tat_start: When the TAT clock started (case classification timestamp)
        transaction_classification: The complaint/category classification

    Returns:
        datetime: The TAT deadline
    """
    # Base TAT periods in days (working days vs calendar days)
    tat_periods: dict[str, int] = {
        "pending_transaction": 7,  # working days
        "evidence_retrieval": 5,
        "policy_evaluation": 10,
        "resolution_proposal": 15,
        "escalation_resolution": 30,  # calendar days
        "default": 15,
    }

    # Determine which TAT period applies based on transaction classification
    # This is a simplified mapping — real implementation would map complaint
    # categories to specific RBI TAT periods
    period_key = transaction_classification.lower()
    days = tat_periods.get(period_key, tat_periods["default"])

    # Compute deadline: add days to start date
    # Note: This uses simple date addition; real implementation would account
    # for working days, holidays, and official RBI calendar
    deadline = tat_start + timedelta(days=days)

    return deadline


def _evaluate_policy_applicable(
    *,
    policy_id: str,
    policy_version: str,
    transaction_classification: str,
    verification: Any,
) -> Dict[str, Any]:
    """Evaluate whether an RBI policy applies to a given transaction.

    Returns dict with:
    - result: "APPROVE" | "REJECT" | "MANUAL_REVIEW"
    - inputs: evaluation inputs dict
    - explanation: human-readable explanation
    - compensation_eligible: boolean

    Never place regulatory rules directly inside LLM prompts (Phase 2 §8).
    Before introducing a regulatory rule: Verify its applicable official source,
    Verify the rule identifier, Verify effective dates, Verify applicable transaction
    type, Verify responsible entity, Verify TAT start condition, Verify applicable
    calendar calculation, Verify compensation conditions, Verify escalation
    requirements.

    Args:
        policy_id: The policy identifier
        policy_version: The policy version
        transaction_classification: The complaint/category classification
        verification: The verification request record

    Returns:
        Evaluation result dictionary
    """
    # Determine result based on policy and transaction classification
    # This is a deterministic rule-based evaluation, not AI-dependent

    classification = transaction_classification.lower()

    # Base result — typically MANUAL_REVIEW for most dispute cases
    # until specific policy is verified and applied
    result = "MANUAL_REVIEW"

    # Evaluation inputs
    inputs: Dict[str, Any] = {
        "policy_id": policy_id,
        "policy_version": policy_version,
        "transaction_classification": transaction_classification,
        "verification_id": getattr(verification, "id", None) if verification else None,
        "verification_state": getattr(verification, "state", None) if verification else None,
        "amount_paise": getattr(verification, "amount", None) if verification else None,
        "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
    }

    # Explanation
    explanation = (
        f"Policy {policy_id} v{policy_version} evaluation for "
        f"transaction classification '{transaction_classification}'. "
        f"Result: {result}. Policy not yet verified against official RBI source. "
        "Every evaluation must retain: Policy identifier, Policy version, Source reference, "
        "Effective date, Transaction classification, Evaluation inputs, Calculation, Result, "
        "Explanation. If applicable policy cannot be established, return an indeterminate "
        "or manual-review outcome."
    )

    # Compensation eligibility — default False until policy is verified
    compensation_eligible = False

    return {
        "result": result,
        "inputs": inputs,
        "explanation": explanation,
        "compensation_eligible": compensation_eligible,
    }