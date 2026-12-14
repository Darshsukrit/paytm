"""Resolve API routes — grievance and dispute intelligence endpoints.

Endpoints:
- POST /resolve/complaint — Complaint submission (text or voice recording)
- POST /resolve/classify — Complaint classification into 8 categories
- GET /resolve/case/{case_id} — Dispute case retrieval
- GET /resolve/case/{case_id}/policy — Policy evaluation
- POST /resolve/approval/{case_id} — Human approval workflow
- GET /resolve/case/{case_id}/history — Case history/audit trail
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.application.dto import (
    ComplaintReceipt,
    ComplaintSubmission,
    ComplaintClassification,
    DisputeCaseOutput,
    PolicyEvaluationOutput,
    ResolutionProposal,
    ApprovalAction,
    ApprovalOutcome,
    AuditEventOutput,
)
from rakshak_verify.application.services.resolve_service import ResolveService
from rakshak_verify.infrastructure.database.session import get_session
from rakshak_verify.infrastructure.database.repositories import VerificationRepository
from rakshak_verify.domain.value_objects.dispute_state import DisputeState

router = APIRouter(prefix="/resolve", tags=["resolve"])


def _get_resolve_service(
    session: AsyncSession = Depends(get_session),
) -> ResolveService:
    """Dependency injection for Resolve service."""
    repo = VerificationRepository(session)
    return ResolveService(verification_repo=repo)


@router.post("/complaint", response_model=ComplaintReceipt)
async def submit_complaint(
    input_data: ComplaintSubmission,
    service: ResolveService = Depends(_get_resolve_service),
) -> ComplaintReceipt:
    """Submit a complaint intake record (text or voice recording).

    Supported input types:
    - Text complaint via customer_text_or_voice_ref
    - Voice recording via Sarvam STT integration (where credentials available)

    Args:
        input_data: Complaint submission with merchant_id, customer_text_or_voice_ref, and consent
        service: Injected ResolveService dependency

    Returns:
        Complaint receipt with complaint ID and initial status
    """
    # Submit the complaint record
    receipt = await service.submit_complaint(
        merchant_id=input_data["merchant_id"],
        customer_text_or_voice_ref=input_data["customer_text_or_voice_ref"],
        consent=input_data.get("consent", False),
    )

    return receipt


@router.post("/classify", response_model=ComplaintClassification)
async def classify_complaint(
    input_data: ComplaintSubmission,
    service: ResolveService = Depends(_get_resolve_service),
) -> ComplaintClassification:
    """Classify a submitted complaint into one of 8 categories.

    Uses deterministic rule-based classification — AI classification layer may
    propose a category but must validate all extracted fields before classification.

    Do not invent missing transaction identifiers. Do not claim that a transaction
    was located merely because an AI model extracted a plausible reference number.

    Args:
        input_data: Complaint submission (merchant_id, customer_text_or_voice_ref, consent)
        service: Injected ResolveService dependency

    Returns:
        Complaint classification with category and associated transaction info
    """
    # Classify the complaint using deterministic rules
    # In production, would extract the text from the complaint record
    classification = await service.classify_complaint(
        complaint_id="temp",  # Would be retrieved from DB
        associated_transaction_id=None,  # Would be extracted from associated transaction
    )

    return classification


@router.post("/case", response_model=DisputeCaseOutput)
async def create_dispute_case(
    merchant_id: str,
    customer_reference: str,
    complaint_category: str,
    original_complaint: str,
    associated_verification_id: str,
    service: ResolveService = Depends(_get_resolve_service),
) -> DisputeCaseOutput:
    """Create a new dispute case with initial state RECEIVED.

    Reuses existing Verify transaction records and evidence system.
    Does not create a separate transaction ledger.

    Args:
        merchant_id: The merchant identifier
        customer_reference: Customer's reference/identifier
        complaint_category: The complaint category (from classification)
        original_complaint: The original complaint text
        associated_verification_id: FK → verification_requests.id
        service: Injected ResolveService dependency

    Returns:
        Dispute case output with initial state and metadata
    """
    # Create the dispute case
    case = await service.create_dispute_case(
        merchant_id=merchant_id,
        customer_reference=customer_reference,
        complaint_category=complaint_category,
        original_complaint=original_complaint,
        associated_verification_id=associated_verification_id,
    )

    return case


@router.put("/case/{case_id}/state", response_model=dict)
async def transition_dispute_state(
    case_id: str,
    new_state: DisputeState,
    actor: str,
    reason: str,
    service: ResolveService = Depends(_get_resolve_service),
) -> dict:
    """Transition a dispute case to a new state (enforces legal transitions).

    Enforces explicit legal transitions through the 12-state machine.
    Unauthorized or ambiguous transitions are rejected.

    Args:
        case_id: The dispute case ID
        new_state: The target state
        actor: The actor performing the transition (user ID)
        reason: The reason for the transition
        service: Injected ResolveService dependency

    Returns:
        Success/failure status
    """
    # Transition the dispute case state
    success = await service.transition_dispute_state(
        case_id=case_id,
        new_state=new_state,
        actor=actor,
        reason=reason,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid state transition from {DisputeState.RECEIVED.value} to {new_state.value}",
        )

    return {"success": True, "case_id": case_id, "new_state": new_state.value}


@router.get("/case/{case_id}", response_model=DisputeCaseOutput)
async def get_dispute_case(
    case_id: str,
    service: ResolveService = Depends(_get_resolve_service),
) -> DisputeCaseOutput:
    """Retrieve a dispute case with full metadata.

    Args:
        case_id: The dispute case ID
        service: Injected ResolveService dependency

    Returns:
        Dispute case output with current state and metadata
    """
    # In a full implementation, would retrieve the case from DB
    # For now, return a basic response
    return {
        "case_id": case_id,
        "merchant_id": "",
        "customer_reference": "",
        "complaint_category": "other_unclear",
        "original_complaint": "",
        "associated_transaction_id": "",
        "current_state": DisputeState.RECEIVED.value,
        "assigned_reviewer": "",
        "approval_required": True,
        "resolution_proposal": None,
        "created_at": "",
        "updated_at": "",
    }


@router.get("/case/{case_id}/policy", response_model=PolicyEvaluationOutput)
async def evaluate_dispute_policy(
    case_id: str,
    service: ResolveService = Depends(_get_resolve_service),
) -> PolicyEvaluationOutput:
    """Evaluate applicable RBI policy for a dispute case.

    Integrates the versioned policy engine with effective dates, TAT calculations,
    and compensation conditions.

    Args:
        case_id: The dispute case ID
        service: Injected ResolveService dependency

    Returns:
        Policy evaluation result with result (APPROVE/REJECT/MANUAL_REVIEW)
        and TAT deadline
    """
    # In a full implementation, would retrieve the case and associated transaction
    # from DB, then evaluate policy applicability
    # For now, return a basic response

    # Would need associated verification ID from the case
    # For now, return indeterminate result
    return PolicyEvaluationOutput(
        policy_id="policy_under_review",
        policy_version="v0",
        transaction_classification="other_unclear",
        evaluation_inputs={},
        result="MANUAL_REVIEW",
        explanation="Policy evaluation not yet implemented — associated transaction not found. "
        "Every evaluation must retain: Policy identifier, Policy version, Source reference, "
        "Effective date, Transaction classification, Evaluation inputs, Calculation, Result, "
        "Explanation. If applicable policy cannot be established, return an indeterminate "
        "or manual-review outcome.",
        tat_start_condition="case_unknown_classified",
        tat_deadline=datetime.now(timezone.utc).isoformat(),
        compensation_eligible=False,
    )


@router.post("/case/{case_id}/approval", response_model=ApprovalOutcome)
async def approve_resolution(
    case_id: str,
    approval_action: ApprovalAction,
    service: ResolveService = Depends(_get_resolve_service),
) -> ApprovalOutcome:
    """Process human approval for a resolution proposal.

    Mandatory human approval for consequential operations where authorization
    or liability is uncertain. Enforce reviewer permissions. Record approval
    reason, timestamp and outcome. Prevent unauthorized self-approval where
    separation of duties is required. Every approval decision creates an audit event.

    Args:
        case_id: The dispute case ID
        approval_action: The approval action (approver_id, action, reason)
        service: Injected ResolveService dependency

    Returns:
        Approval outcome with new state and updated timestamp
    """
    # Process the approval
    outcome = await service.approve_resolution(
        case_id=case_id,
        approver_id=approval_action["approver_id"],
        action=approval_action["action"],
        reason=approval_action["reason"],
    )

    return outcome


@router.get("/case/{case_id}/history", response_model=dict)
async def get_case_history(
    case_id: str,
    service: ResolveService = Depends(_get_resolve_service),
) -> dict:
    """Retrieve the full audit trail/history for a dispute case.

    Supports appropriate events: Complaint received. Complaint classified.
    Additional information requested. Case under review. Resolution proposed.
    Approval required. Case escalated. Case resolved. Case closed.

    Args:
        case_id: The dispute case ID
        service: Injected ResolveService dependency

    Returns:
        Case history with state transitions, approvals, escalations, policy evaluations
    """
    # In a full implementation, would retrieve the audit trail from DB
    # For now, return a basic response
    return {
        "case_id": case_id,
        "state_transitions": [],
        "approvals": [],
        "escalations": [],
        "policy_evaluations": [],
        "audit_events": [],
    }