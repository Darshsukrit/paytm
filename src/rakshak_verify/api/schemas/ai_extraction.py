"""AI Extraction Contract schemas — strict schemas for OCR/AI extraction output.

These schemas validate AI/OCR extraction results without ever allowing the AI
to confirm, assign, or override VERIFIED status. All extractions are associate
d with original evidence and go through deterministic reconciliation.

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
from typing import Optional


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

    # Temporal information
    displayed_timestamp: Optional[str] = None  # As shown on the receipt/screen

    # Beneficiary information
    beneficiary_name: Optional[str] = None
    beneficiary_account: Optional[str] = None

    # Model/provenance
    model_name: Optional[str] = None  # e.g., "gpt-4o", "tesseract-5"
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
        has_amount = self.amount_in_paise is not None and self.amount_in_paise >= 0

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
    raw_output: Optional[dict] = None  # Original AI/OCR output for debugging
    extraction_source: Optional[str] = None  # e.g., "tesseract", "gpt-4o-vision"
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

    def to_reconciliation_input(self) -> dict:
        """Convert to a dict suitable for reconciliation engine input.

        Note: This does NOT determine verification state. It merely provides
        data fields that the reconciliation engine may consider alongside
        provider results.
        """
        result: dict = {}
        if self.claim.utr_reference is not None:
            result["utr_reference"] = self.claim.utr_reference
        if self.claim.amount_in_paise is not None:
            result["amount_in_paise"] = self.claim.amount_in_paise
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
class MalformedExtractionError(Exception):
    """Raised when AI/OCR output cannot be parsed into an ExtractionClaim.

    This is NOT a silent fallback — the error is raised, the extraction is
    rejected, and the verification remains in its prior state. No AI
    confidence override occurs.
    """

    claim: ExtractionClaim
    raw_output: dict
    reason: str  # Human-readable reason for rejection

    def __str__(self) -> str:
        return f"MalformedExtractionError: {self.reason}"
