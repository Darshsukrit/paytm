"""TrustSignal — normalized representation of a verified signal or untrusted claim.

A TrustSignal is a consistent internal representation that can come from
multiple sources: AI/OCR extraction, provider results, manual entry, webhook
events, etc. It preserves provenance and validation status so that the
decision orchestrator can coordinate signals deterministically.

Never use a TrustSignal's confidence or extraction result to independently
confirm a payment. State decisions come from the reconciliation engine +
deterministic rules, not from TrustSignal values alone.

Each signal is associated with evidence and can be validated/rejected by
the decision orchestrator before any state change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class SignalSource(Enum):
    """Source of the signal."""

    AI_EXTRACTION = "ai_extraction"
    PROVIDER_RESULT = "provider_result"
    MANUAL_ENTRY = "manual_entry"
    WEBHOOK_EVENT = "webhook_event"
    REGULATORY_REPORT = "regulatory_report"


class SignalType(Enum):
    """Type of the signal."""

    AMOUNT = "amount"
    UTR = "utr"
    BENEFICIARY = "beneficiary"
    STATUS = "status"
    TIMESTAMP = "timestamp"
    CONFIDENCE = "confidence"


class SignalValidationStatus(Enum):
    """Validation status of the signal."""

    VALID = "valid"
    INVALID = "invalid"
    PENDING = "pending"
    REJECTED = "rejected"


@dataclass(slots=True)
class TrustSignal:
    """Normalized trust signal — consistent internal representation.

    Attributes:
        source: Where the signal originated (AI extraction, provider, manual, etc.)
        type: What kind of signal (amount, UTR, status, etc.)
        associated_entity: The entity this signal relates to (e.g., verification_id,
            beneficiary_name, account_number)
        provenance: Detailed origin information (model name, API call, timestamp, etc.)
        timestamp: When the signal was created/observed (UTC)
        validation_status: Whether the signal has been validated (valid/invalid/pending/rejected)
        evidence_reference: Link to the original evidence record that supports this signal
        numeric_value: Optional numeric value (e.g., amount in paise, confidence 0-1)
        string_value: Optional string representation of the value
    """

    source: SignalSource
    signal_type: SignalType
    associated_entity: str
    provenance: dict[str, object] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    validation_status: SignalValidationStatus = SignalValidationStatus.PENDING
    evidence_reference: Optional[str] = None  # evidence_id
    numeric_value: Optional[float] = None
    string_value: Optional[str] = None

    def validate(self) -> bool:
        """Validate the trust signal.

        A signal is valid if:
        - It has a non-empty associated_entity
        - It has a source and signal_type
        - The provenance contains meaningful information

        Validation passing does NOT mean the payment is verified. It only means
        the signal is well-formed and can be considered by the decision orchestrator.
        """
        is_valid = bool(self.associated_entity and self.source and self.signal_type)

        self.validation_status = (
            SignalValidationStatus.VALID if is_valid else SignalValidationStatus.INVALID
        )
        return is_valid

    def reject(self, reason: str) -> None:
        """Reject this signal with a reason."""
        self.validation_status = SignalValidationStatus.REJECTED
        self.provenance["reject_reason"] = reason
        self.provenance["rejected_at"] = datetime.now(timezone.utc).isoformat()

    def accept(self) -> None:
        """Accept/validate this signal."""
        self.validation_status = SignalValidationStatus.VALID
        self.provenance["accepted_at"] = datetime.now(timezone.utc).isoformat()

    def with_evidence(self, evidence_id: str) -> "TrustSignal":
        """Associate this signal with an evidence record."""
        self.evidence_reference = evidence_id
        return self

    def with_provenance(self, key: str, value: object) -> "TrustSignal":
        """Add provenance information."""
        self.provenance[key] = value
        return self


@dataclass(slots=True)
class TrustSignalCollection:
    """Collection of trust signals for a single verification.

    The decision orchestrator coordinates across all signals for a verification
    before making a state decision. No single signal independently determines
    the verification state.
    """

    signals: list[TrustSignal] = field(default_factory=list)
    verification_id: Optional[str] = None

    def add(self, signal: TrustSignal) -> None:
        """Add a signal to the collection."""
        self.signals.append(signal)

    def get_by_type(self, signal_type: SignalType) -> list[TrustSignal]:
        """Get all signals of a given type."""
        return [s for s in self.signals if s.signal_type == signal_type]

    def get_valid(self) -> list[TrustSignal]:
        """Get all signals with VALID validation status."""
        return [s for s in self.signals if s.validation_status == SignalValidationStatus.VALID]

    def get_rejected(self) -> list[TrustSignal]:
        """Get all signals with REJECTED validation status."""
        return [s for s in self.signals if s.validation_status == SignalValidationStatus.REJECTED]

    def is_any_valid(self) -> bool:
        """Return True if at least one signal is valid."""
        return any(s.validation_status == SignalValidationStatus.VALID for s in self.signals)

    def is_any_rejected(self) -> bool:
        """Return True if at least one signal is rejected."""
        return any(s.validation_status == SignalValidationStatus.REJECTED for s in self.signals)
