"""DTOs for Shield and Resolve application services.

Extends the existing DTO framework with consumer protection and grievance
intelligence data transfer objects.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any, TypedDict

from pydantic import BaseModel, Field


# ── Shield DTOs ──────────────────────────────────────────────────────────────


class PaymentContextInput(BaseModel):
    """Input for payment context analysis (Shield)."""

    merchant_id: str = Field(description="Merchant identifier")
    input_type: str = Field(description='Input type: "sms" | "whatsapp" | "qr_context" | "beneficiary" | "amount"')
    input_reference: str = Field(description="Reference to the original message/QR/beneficiary record")
    input_payload: Dict[str, Any] = Field(description="Raw message/QR/beneficiary data")
    consent: bool = Field(description="Whether user consent for analysis was obtained")


class RiskAssessmentOutput(BaseModel):
    """Output from Shield risk assessment."""

    risk_level: str = Field(description="LOW | MEDIUM | HIGH | INSUFFICIENT_INFORMATION")
    risk_indicators: List[Dict[str, Any]] = Field(default_factory=list, description="Extracted risk indicators")
    explanation: str = Field(description="Human-readable explanation (advisory only)")
    rule_version: str = Field(default="v3", description="Rule version, e.g., v3")
    evaluated_at: str = Field(description="ISO timestamp")
    evidence_reference: Optional[str] = Field(default=None, description="Link to evidence record")


class SmsAnalysisInput(BaseModel):
    """Input for SMS message analysis (Shield)."""

    merchant_id: str = Field(description="Merchant identifier")
    sms_text: str = Field(description="SMS text message content")
    consent: bool = Field(description="Whether user consent for analysis was obtained")


class SmsAnalysisOutput(BaseModel):
    """Output from SMS message analysis (Shield)."""

    risk_level: str = Field(description="LOW | MEDIUM | HIGH | INSUFFICIENT_INFORMATION")
    detected_indicators: List[Dict[str, Any]] = Field(default_factory=list, description="Extracted risk indicators")
    explanation: str = Field(description="Human-readable explanation (advisory only)")
    rule_version: str = Field(default="v3", description="Rule version")
    evaluated_at: str = Field(description="ISO timestamp")


class QrAnalysisInput(BaseModel):
    """Input for QR code analysis (Shield)."""

    merchant_id: str = Field(description="Merchant identifier")
    qr_data: str = Field(description="QR code data string")
    filename: Optional[str] = Field(default=None, description="Optional filename reference")


class QrAnalysisOutput(BaseModel):
    """Output from QR code analysis (Shield)."""

    payment_intent: str = Field(description="PAY | COLLECT | UNKNOWN")
    vpa: str = Field(description="Virtual Payment Address, may be empty")
    beneficiary_name: str = Field(description="Displayed payee name, may be empty")
    amount: int = Field(description="Amount in paise, 0 if not present")
    currency: str = Field(default="INR", description="Currency code")
    transaction_reference: str = Field(default="", description="UTR or reference number")
    display_name: str = Field(description="Human-readable display name")
    validation_status: str = Field(description="valid | malformed | unsafe")
    parse_error: str = Field(default="", description="Error detail if parsing failed")
    currency: str  # Currency code (e.g., "INR")
    transaction_reference: str  # UTR or reference number (may be empty)
    display_name: str  # Human-readable display name
    validation_status: str  # "valid" | "malformed" | "unsafe"
    parse_error: str  # Error detail if parsing failed


class BeneficiaryIntelligenceOutput(BaseModel):
    """Output from beneficiary intelligence analysis (Shield)."""

    beneficiary_name: str = Field(description="Beneficiary name")
    is_familiar: bool = Field(description="Whether beneficiary is previously seen for this merchant")
    familiarity_signals: List[str] = Field(default_factory=list, description="Familiarity signals (e.g., previously_seen, new_beneficiary)")
    risk_level: str = Field(description="LOW | MEDIUM | HIGH | INSUFFICIENT_INFORMATION")
    explanation: str = Field(description="Human-readable explanation")


class AmountAnomalyOutput(BaseModel):
    """Output from amount anomaly analysis (Shield)."""

    amount_paise: int = Field(description="The amount under analysis in paise")
    baseline_range_paise: Optional[str] = Field(default=None, description="Baseline range, e.g., '500-800' or None")
    is_anomaly: bool = Field(description="Whether amount deviates from baseline")
    anomaly_level: str = Field(description="LOW | MEDIUM | HIGH | INSUFFICIENT_DATA")
    explanation: str = Field(description="Deterministic explanation")


# ── Resolve DTOs ─────────────────────────────────────────────────────────────


class ComplaintSubmission(BaseModel):
    """Input for complaint submission (Resolve)."""

    merchant_id: str = Field(description="Merchant identifier")
    customer_text_or_voice_ref: str = Field(description="Text or voice recording reference")
    consent: bool = Field(description="Whether user consent for analysis was obtained")


class ComplaintReceipt(BaseModel):
    """Receipt for complaint submission (Resolve)."""

    complaint_id: str = Field(description="Unique complaint identifier")
    customer_reference: str = Field(description="Customer reference/identifier")
    status: str = Field(description="Current status", pattern=r"^(RECEIVED|CLASSIFIED|IN_PROGRESS|RESOLVED|CLOSED)$")
    submitted_at: str  # ISO timestamp


class ComplaintClassification(BaseModel):
    """Output from complaint classification (Resolve)."""

    complaint_category: str = Field(description="One of 8 categories")
    transaction_id: Optional[str] = Field(default=None, description="Associated verification_request ID (optional)")
    amount_paise: Optional[int] = Field(default=None, description="Associated amount (optional)")
    timestamp: str = Field(description="When the transaction occurred")
    payment_channel: str = Field(description='e.g., "UPI", "IMPS", "NEFT", "RTGS", "CREDIT_CARD"')
    confidence: float = Field(default=1.0, description="0.0 to 1.0, informational only")


class DisputeCaseOutput(BaseModel):
    """Output from dispute case retrieval (Resolve)."""

    case_id: str = Field(description="Dispute case ID")
    merchant_id: str = Field(description="Merchant identifier")
    customer_reference: str = Field(description="Customer reference/identifier")
    complaint_category: str = Field(description="Complaint category")
    original_complaint: str = Field(description="Original complaint text")
    associated_transaction_id: str = Field(description="FK → verification_requests.id", default="")
    current_state: str = Field(description="Current state RECEIVED → CLOSED")
    assigned_reviewer: str = Field(description="User ID of assigned reviewer", default="")
    approval_required: bool = Field(description="Whether approval is required", default=True)
    resolution_proposal: Optional[Dict[str, Any]] = Field(default=None, description="AI-generated resolution proposal")
    created_at: str = Field(description="ISO timestamp")
    updated_at: str = Field(description="ISO timestamp")


class ResolutionProposal(TypedDict):
    """Output from resolution proposal engine (Resolve)."""

    proposed_outcome: str  # One of the allowed outcomes
    ai_suggested_text: str  # AI-generated recommendation text (separate from deterministic eval)
    human_approved: bool
    approval_reason: Optional[str]
    approval_timestamp: Optional[str]
    recommended_actions: List[str]


class PolicyEvaluationOutput(BaseModel):
    """Output from policy evaluation (Resolve)."""

    policy_id: str = Field(description="Policy identifier")
    policy_version: str = Field(description="Policy version")
    transaction_classification: str = Field(description="Transaction classification")
    evaluation_inputs: Dict[str, Any] = Field(description="Evaluation inputs dictionary")
    result: str = Field(description="Result: APPROVE/REJECT/MANUAL_REVIEW")
    explanation: str = Field(description="Human-readable explanation")
    tat_start_condition: str = Field(description="When TAT clock started")
    tat_deadline: str = Field(description="RBI-mandated TAT deadline")
    compensation_eligible: bool = Field(description="Whether compensation conditions met")


# ── Shared DTOs ─────────────────────────────────────────────────────────────


class ApprovalAction(BaseModel):
    """Input for approval workflow (shared by Shield and Resolve)."""

    approver_id: str = Field(description="User ID of the approver")
    action: str = Field(description='Action: "APPROVE" | "REJECT" | "REQUEST_MORE_INFO" | "ESCALATE"')
    reason: str = Field(description="Human-readable reason")


class ApprovalOutcome(BaseModel):
    """Output from approval workflow (shared by Shield and Resolve)."""

    approved: bool = Field(description="Whether approval was granted")
    outcome: str = Field(description="Outcome: approved/rejected/info_requested/escalated")
    new_state: str = Field(description="Resulting state string")
    updated_at: str = Field(description="ISO timestamp")


class AuditEventOutput(TypedDict):
    """Standardized audit event output (shared by Shield and Resolve)."""

    timestamp: str  # ISO UTC
    action: str  # e.g., "risk_evaluation", "state_transition", "approval"
    actor: str  # User ID or system
    entity_type: str  # e.g., "risk_signal", "dispute_case", "approval"
    entity_id: str  # Record ID
    old_state: Optional[str]
    new_state: Optional[str]
    details: str  # Human-readable details


# Evidence DTOs (for evidence service compatibility)

class EvidenceRecordDTO(TypedDict):
    """DTO for evidence record representation."""

    evidence_id: str
    merchant_id: str
    verification_request_id: str
    evidence_type: str  # "qr_analysis" | "sms_analysis" | "beneficiary_intelligence" | "amount_anomaly" | "other"
    source_hash: str
    chain_valid: bool
    recorded_at: str
    metadata: Dict[str, Any]


class EvidenceResponseDTO(TypedDict):
    """DTO for evidence response serialization."""

    evidence_id: str
    merchant_id: str
    verification_request_id: str
    evidence_type: str
    source_hash: str
    chain_valid: bool
    recorded_at: str
    metadata: Dict[str, Any]
    download_url: Optional[str]


# Verification DTOs (for verification service compatibility)

class CreateVerificationResult(TypedDict):
    """Result of verification creation."""

    verification_id: str
    status: str  # "PENDING" | "VERIFIED" | "MISMATCH" | "NOT_FOUND" | "POSSIBLE_DUPLICATE" | "UNVERIFIABLE" | "PROVIDER_UNAVAILABLE"
    amount_paise: int
    provider: str
    transaction_id: str
    verified_at: Optional[str]


class GetVerificationResult(TypedDict):
    """Result of verification retrieval."""

    verification_id: str
    merchant_id: str
    status: str
    amount_paise: int
    provider: str
    transaction_id: str
    created_at: str
    updated_at: Optional[str]
    verified_at: Optional[str]
    evidence_id: Optional[str]


class GetEvidenceResult(TypedDict):
    """Result of evidence retrieval."""

    evidence_id: str
    verification_id: str
    evidence_type: str
    source_hash: str
    chain_valid: bool
    recorded_at: str
    metadata: Dict[str, Any]


class VerifyRequestDTO(TypedDict):
    """Input for verification request creation."""

    merchant_id: str
    amount_paise: int
    provider: str
    transaction_id: str
    reference_id: str


class VerifyResponseDTO(TypedDict):
    """Output for verification response."""

    verification_id: str
    status: str
    amount_paise: int
    provider: str
    transaction_id: str
    verified: bool
    evidence_id: Optional[str]