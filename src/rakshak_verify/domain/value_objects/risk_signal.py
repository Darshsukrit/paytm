"""RiskSignal — normalized risk indicator for Shield consumer protection.

A RiskSignal is a normalized internal representation of a suspicious indicator
extracted from payment context (SMS, WhatsApp messages, QR codes, beneficiary
data, amount data). Risk signals are validated by the deterministic risk
evaluator and never independently confirm or authorize a payment.

Each signal preserves provenance and can be accepted/rejected by the risk
evaluator before any recommendation is produced.

Risk score is labeled as an internal risk indicator, NOT as a probability
that fraud has occurred.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class RiskLevel(str, Enum):
    """Risk level assessed from collected signals."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


class RiskIndicator(str, Enum):
    """Specific risk indicators extracted from payment context.

    These are deterministic extraction results — the AI provider must not
    return an authoritative financial risk decision. All indications are
    advisory only.
    """

    # Urgency and pressure indicators
    URGENCY = "urgency"  # Message creates false urgency/pressure
    COERCION = "coercion"  # Message implies coercion or threats
    SUSPICIOUS_COLLECT = "suspicious_collect"  # Collect-payment language
    THREATS = "threats"  # Explicit threats of harm

    # Impersonation and beneficiary indicators
    IMPERSONATION = "impersonation"  # Claims to be someone else
    UNUSUAL_BENEFICIARY = "unusual_beneficiary"  # Beneficiary not previously known
    ADVANCE_PAYMENT = "advance_payment"  # Request for advance/payment before service

    CONFIDENTIAL_REQUEST = "confidential_information_request"

    # Amount and transaction anomalies
    UNUSUAL_AMOUNT = "unusual_amount"  # Amount deviates from baseline
    LARGE_AMOUNT = "large_amount"  # Amount exceeds typical threshold
    MISMATCHED_AMOUNT = "mismatched_amount"  # Amount doesn't match expected

    # QR and code anomalies
    MALFORMED_QR = "malformed_qr"  # QR code could not be parsed
    UNUSUAL_QR_DESTINATION = "unusual_qr_destination"  # QR URI is suspicious


@dataclass(slots=True)
class RiskSignal:
    """Normalized risk signal — consistent internal representation.

    Attributes:
        indicator: The specific risk indicator type
        source: Where the signal originated (ai_extraction, manual_entry, etc.)
        associated_entity: The entity this signal relates to (e.g., verification_id,
            beneficiary_name, transaction_id)
        provenance: Detailed origin information (model name, API call, timestamp, etc.)
        timestamp: When the signal was created/observed (UTC)
        validation_status: Whether the signal has been validated (valid/invalid/pending/rejected)
        numeric_value: Optional numeric value (e.g., risk score 0-1, amount in paise)
        string_value: Optional string representation of the value (e.g., extracted text)
        evidence_reference: Link to the original evidence record that supports this signal
    """

    indicator: RiskIndicator
    source: str  # SignalSource enum as string for flexibility
    associated_entity: str
    provenance: dict[str, object] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    validation_status: str = "pending"  # "valid" | "invalid" | "pending" | "rejected"
    numeric_value: Optional[float] = None  # e.g., risk score 0.0-1.0
    string_value: Optional[str] = None  # extracted text, beneficiary name, etc.
    evidence_reference: Optional[str] = None  # evidence_id

    def validate(self) -> bool:
        """Validate the risk signal.

        A signal is valid if:
        - It has a non-empty associated_entity
        - It has an indicator and source
        - The provenance contains meaningful information

        Validation passing does NOT mean the payment is at risk. It only means
        the signal is well-formed and can be considered by the risk evaluator.
        """
        is_valid = bool(
            self.associated_entity and self.indicator and self.source and self.provenance
        )

        self.validation_status = "valid" if is_valid else "invalid"
        return is_valid

    def reject(self, reason: str) -> None:
        """Reject this risk signal with a reason."""
        self.validation_status = "rejected"
        self.provenance["reject_reason"] = reason
        self.provenance["rejected_at"] = datetime.now(timezone.utc).isoformat()

    def accept(self) -> None:
        """Accept/validate this risk signal."""
        self.validation_status = "valid"
        self.provenance["accepted_at"] = datetime.now(timezone.utc).isoformat()

    def with_evidence(self, evidence_id: str) -> "RiskSignal":
        """Associate this signal with an evidence record."""
        self.evidence_reference = evidence_id
        return self

    def with_provenance(self, key: str, value: object) -> "RiskSignal":
        """Add provenance information."""
        self.provenance[key] = value
        return self


@dataclass(slots=True)
class RiskSignalCollection:
    """Collection of risk signals for a payment context analysis.

    The deterministic risk evaluator coordinates across all signals for a
    payment context analysis before producing a risk level recommendation.
    No single signal independently determines the risk level — decisions are
    deterministic and auditable.
    """

    signals: list[RiskSignal] = field(default_factory=list)
    provenance: dict[str, object] = field(default_factory=dict)
    analysis_id: Optional[str] = None  # Link to shield_analysis_request

    def add(self, signal: RiskSignal) -> None:
        """Add a signal to the collection."""
        self.signals.append(signal)

    def get_by_indicator(self, indicator: RiskIndicator) -> list[RiskSignal]:
        """Get all signals of a given indicator type."""
        return [s for s in self.signals if s.indicator == indicator]

    def get_valid(self) -> list[RiskSignal]:
        """Get all signals with valid validation status."""
        return [s for s in self.signals if s.validation_status == "valid"]

    def get_rejected(self) -> list[RiskSignal]:
        """Get all signals with rejected validation status."""
        return [s for s in self.signals if s.validation_status == "rejected"]

    def is_any_valid(self) -> bool:
        """Return True if at least one signal is valid."""
        return any(s.validation_status == "valid" for s in self.signals)

    def is_any_rejected(self) -> bool:
        """Return True if at least one signal is rejected."""
        return any(s.validation_status == "rejected" for s in self.signals)
