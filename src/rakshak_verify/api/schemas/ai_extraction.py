"""AI Extraction Contract schemas — strict schemas for OCR/AI extraction output.

These schemas validate AI/OCR extraction results without ever allowing the AI
to confirm, assign, or override VERIFIED status. All extractions are associated
with original evidence and go through deterministic reconciliation.

Constraints (never violated):
- AI never confirms payment
- AI never assigns VERIFIED
- AI never overrides provider status
- AI never overrides merchant ownership
- AI never bypasses reconciliation
- AI never authorizes financial actions
- Malformed output safely rejected (validation error, not silent fallback)
- OCR failure does not disappear evidence — evidence remains in prior state
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


class ExtractionStatus(str, Enum):
    """Explicit outcome status for an AI extraction attempt."""

    EXTRACTED = "EXTRACTED"
    INCOMPLETE = "INCOMPLETE"
    MALFORMED = "MALFORMED"
    LOW_QUALITY = "LOW_QUALITY"
    CORRUPT_EVIDENCE = "CORRUPT_EVIDENCE"
    UNSUPPORTED_FILE = "UNSUPPORTED_FILE"
    TIMEOUT = "TIMEOUT"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ExtractionFailureCategory(str, Enum):
    """Categorized failure reason for audit and observability."""

    NONE = "NONE"
    CONFIGURATION = "CONFIGURATION"
    RATE_LIMIT = "RATE_LIMIT"
    PROVIDER_OUTAGE = "PROVIDER_OUTAGE"
    TIMEOUT = "TIMEOUT"
    NETWORK = "NETWORK"
    EMPTY_RESPONSE = "EMPTY_RESPONSE"
    MALFORMED_JSON = "MALFORMED_JSON"
    SCHEMA_VALIDATION = "SCHEMA_VALIDATION"
    INCOMPLETE_FIELDS = "INCOMPLETE_FIELDS"
    LOW_QUALITY_IMAGE = "LOW_QUALITY_IMAGE"
    CORRUPT_EVIDENCE = "CORRUPT_EVIDENCE"
    UNSUPPORTED_FILE = "UNSUPPORTED_FILE"
    STORAGE_ACCESS = "STORAGE_ACCESS"
    INTERNAL = "INTERNAL"


class GeminiRawExtractionSchema(BaseModel):
    """Strict Pydantic schema for raw Gemini JSON output.

    extra="forbid" rejects any unexpected or injected fields.
    StrictInt rejects floats, strings, and booleans for amount_in_paise.
    Missing amounts remain None and are never coerced to 0.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    utr_reference: Optional[str] = Field(default=None, max_length=128)
    amount: Optional[str] = Field(default=None, max_length=64)
    amount_in_paise: Optional[StrictInt] = Field(default=None, ge=0, le=10_000_000_000)
    currency: Optional[str] = Field(default=None, max_length=8)
    displayed_timestamp: Optional[str] = Field(default=None, max_length=64)
    beneficiary_name: Optional[str] = Field(default=None, max_length=255)
    is_unreadable: StrictBool = Field(default=False)
    unreadable_reason: Optional[str] = Field(default=None, max_length=255)


class ExtractionMetadata(BaseModel):
    """Auditable metadata recorded for every extraction execution."""

    model_config = ConfigDict(extra="forbid")

    extraction_status: ExtractionStatus
    provider: str = Field(max_length=64)
    model_version: Optional[str] = Field(default=None, max_length=128)
    evidence_id: str = Field(max_length=64)
    evidence_sha256: str = Field(max_length=64)
    extracted_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    schema_valid: bool
    failure_category: ExtractionFailureCategory
    correlation_id: str = Field(max_length=64)
    case_id: Optional[str] = Field(default=None, max_length=64)
    error_detail: Optional[str] = Field(default=None, max_length=500)


@dataclass(slots=True)
class ExtractionClaim:
    """A single extraction claim from AI/OCR output.

    All fields are optional — missing fields do NOT trigger VERIFIED.
    The claim is always associated with original evidence and goes through
    deterministic reconciliation; it never independently confirms a payment.
    """

    # Transaction reference numbers
    utr_reference: Optional[str] = None  # UTR/transaction reference number
    transaction_reference: Optional[str] = None  # Alternative ref number

    # Amount information
    amount: Optional[str] = None  # Raw amount string (e.g., "₹1,000.00")
    amount_in_paise: Optional[int] = None  # Derived, validated int paise
    currency: Optional[str] = None  # Preserved only when supported by evidence

    # Temporal information
    displayed_timestamp: Optional[str] = None  # As shown on the receipt/screen

    # Beneficiary information
    beneficiary_name: Optional[str] = None
    beneficiary_account: Optional[str] = None

    # Model/provenance
    model_name: Optional[str] = None  # e.g., "gemini-2.5-flash"
    provider_id: Optional[str] = None  # OCR/model provider identifier

    # Association
    evidence_id: Optional[str] = None  # Link to original evidence record
    extraction_confidence: Optional[float] = None  # 0.0 to 1.0, informational only

    # Strict constraints enforcement
    _validated: bool = field(default=False, repr=False, compare=False)

    def validate(self) -> bool:
        """Validate the extraction claim.

        Returns True if the claim has at minimum a non-empty utr_reference
        or amount_in_paise. Missing both means the claim is incomplete but
        not invalid — it just cannot influence state.

        Important: validation passing does NOT mean the payment is verified.
        """
        has_utr = self.utr_reference is not None and self.utr_reference.strip() != ""
        has_amount = (
            self.amount_in_paise is not None
            and not isinstance(self.amount_in_paise, bool)
            and self.amount_in_paise >= 0
        )

        self._validated = has_utr or has_amount
        return self._validated

    def is_valid_for_routing(self) -> bool:
        """Check if this claim can be routed to reconciliation.

        A claim that fails validation should be rejected (returned to OCR/AI
        for retry) rather than silently used as evidence.
        """
        return self.validate() and self.evidence_id is not None


@dataclass(slots=True)
class ExtractionResult:
    """Result of AI/OCR extraction for a verification evidence file.

    The result is associated with original evidence and used as input to
    deterministic reconciliation. It never independently confirms VERIFIED.

    Constraints (enforced at schema level):
    - AI never assigns VERIFIED
    - AI never overrides provider status
    - AI never overrides merchant ownership
    - AI never authorizes financial actions
    - Malformed output produces validation error, not silent fallback
    """

    claim: ExtractionClaim
    raw_output: Optional[dict[str, object]] = None  # Original AI/OCR output for debugging
    extraction_source: Optional[str] = None  # e.g., "gemini"
    model_name: Optional[str] = None
    extraction_timestamp: Optional[str] = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def validate(self) -> bool:
        """Validate the extraction result.

        Returns True if the claim within is valid. Note: validation passing
        does NOT mean the payment is verified — only deterministic reconciliation
        can determine state.
        """
        return self.claim.validate()

    def to_reconciliation_input(self) -> dict[str, object]:
        """Convert to a dict suitable for reconciliation engine input.

        Note: This does NOT determine verification state. It merely provides
        untrusted candidate fields that the reconciliation engine may consider
        alongside authoritative provider results.
        """
        result: dict[str, object] = {}
        if self.claim.utr_reference is not None:
            result["utr_reference"] = self.claim.utr_reference
        if self.claim.amount_in_paise is not None:
            result["amount_in_paise"] = self.claim.amount_in_paise
        if self.claim.currency is not None:
            result["currency"] = self.claim.currency
        if self.claim.displayed_timestamp is not None:
            result["displayed_timestamp"] = self.claim.displayed_timestamp
        if self.claim.beneficiary_name is not None:
            result["beneficiary_name"] = self.claim.beneficiary_name
        if self.claim.model_name is not None:
            result["model_name"] = self.claim.model_name
        if self.claim.provider_id is not None:
            result["provider_id"] = self.claim.provider_id
        return result


@dataclass(slots=True)
class ExtractionOutcome:
    """Combined untrusted extraction outcome + auditable metadata."""

    metadata: ExtractionMetadata
    result: Optional[ExtractionResult] = None
    untrusted: bool = True  # Always True — AI output never confirms payment


@dataclass(slots=True)
class MalformedExtractionError(Exception):
    """Raised when AI/OCR output cannot be parsed into an ExtractionClaim.

    This is NOT a silent fallback — the error is raised, the extraction is
    rejected, and the verification remains in its prior state. No AI
    confidence override occurs.
    """

    claim: ExtractionClaim
    raw_output: dict[str, object]
    reason: str  # Human-readable reason for rejection

    def __str__(self) -> str:
        return f"MalformedExtractionError: {self.reason}"
