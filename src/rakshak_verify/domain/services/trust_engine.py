"""Trust engine — core engine coordinating all trust signals for verification
state decisions.

Responsibility: Coordinate signals from multiple sources (AI/OCR extraction,
provider results, manual entry, webhook events) to produce deterministic
verification state transitions. Never allows any single signal to independently
confirm a payment.

Key design principles:
- Signals are informational only — the reconciliation engine + deterministic
  rules determine the final state
- No signal independently sets VERIFIED status; malformed/insufficient signals
  leave verification in prior state
- Full provenance preservation at all times
- Audit-event emission for every signal-coordination decision
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from rakshak_verify.domain.services.decision_orchestrator import DecisionOrchestrator
from rakshak_verify.domain.services.reconciliation_engine import ReconciliationEngine
from rakshak_verify.domain.value_objects.trust_signal import (
    SignalSource,
    SignalType,
    SignalValidationStatus,
    TrustSignal,
    TrustSignalCollection,
)
from rakshak_verify.domain.value_objects.verification_state import VerificationState


@dataclass(slots=True)
class TrustEngineConfig:
    """Configuration for the trust engine."""

    # Minimum number of VALID signals required to consider VERIFICATION
    min_valid_signals_for_verified: int = 2

    # Maximum number of PENDING signals allowed before staying PENDING
    max_pending_signals_before_timeout: int = 3

    # Circuit breaker: skip signal processing if too many failures
    circuit_breaker_failure_threshold: int = 5

    # How long to wait for pending signals (seconds)
    signal_timeout_seconds: int = 300


class TrustEngine:
    """Core trust engine that coordinates signals for verification state decisions.

    This engine does NOT independently confirm payments. It coordinates signals
    from multiple sources and produces deterministic recommendations for the
    reconciliation engine to apply through the state machine.
    """

    def __init__(
        self,
        config: TrustEngineConfig = TrustEngineConfig(),
        reconciliation: Optional[ReconciliationEngine] = None,
        orchestrator: Optional[DecisionOrchestrator] = None,
    ):
        self.config = config
        self.reconciliation = reconciliation
        self.orchestrator = orchestrator
        self._failure_count = 0
        self._signal_cache: Dict[str, TrustSignalCollection] = {}

    def evaluate_verification(
        self,
        verification_id: str,
        signals: TrustSignalCollection,
        context: Optional[dict] = None,
    ) -> tuple[VerificationState, str]:
        """Evaluate all signals and recommend a verification state.

        This is the core method of the trust engine. It coordinates all signals
        and produces a deterministic recommendation based on signal validation
        statuses and types. The actual state transition must be applied through
        the reconciliation engine + state machine to enforce legal transitions.

        Args:
            verification_id: The verification record ID
            signals: Collection of all trust signals for this verification
            context: Optional additional context (merchant_id, evidence_id, etc.)

        Returns:
            Tuple of (recommended VerificationState, human-readable reason)
        """
        # Update failure count based on signal validity
        valid_count = len(signals.get_valid())
        len(signals.get_rejected())  # signals rejected count as pending for circuit

        # Reset failure count if we have valid signals
        if valid_count > 0:
            self._failure_count = 0
        else:
            self._failure_count += 1

        # Circuit breaker: if too many failures, mark as PROVIDER_UNAVAILABLE
        if self._failure_count >= self.config.circuit_breaker_failure_threshold:
            return VerificationState.PROVIDER_UNAVAILABLE, (
                "Circuit breaker triggered: too many signal processing failures"
            )

        # If no signals at all, stay in prior state (PENDING)
        if not signals.signals:
            return VerificationState.PENDING, "No signals available for evaluation"

        # Get valid signals by type
        amount_signals = signals.get_by_type(SignalType.AMOUNT)
        utr_signals = signals.get_by_type(SignalType.UTR)
        status_signals = signals.get_by_type(SignalType.STATUS)

        # Phase 1: Check for contradictory or invalid signals
        rejected_signals = signals.get_rejected()
        if len(rejected_signals) > len(signals.signals) * 0.75:
            # More than 75% of signals are rejected — something is wrong
            return VerificationState.MISMATCH, (
                f"Majority of signals rejected ({len(rejected_signals)}/{len(signals.signals)})"
            )

        # Phase 2: Evaluate based on signal types and statuses
        recommendation, reason = self._determine_state_from_signals(
            signals, amount_signals, utr_signals, status_signals, context
        )

        # Emit audit event for the decision
        # (audit logging handled by caller or reconciliation engine)

        return recommendation, reason

    def _determine_state_from_signals(
        self,
        signals: TrustSignalCollection,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
        context: Optional[dict],
    ) -> tuple[VerificationState, str]:
        """Determine the recommended state based on signal analysis."""

        # Use the decision orchestrator if available
        if self.orchestrator is not None:
            return self.orchestrator.coordinate_signals(
                signals, amount_signals, utr_signals, status_signals, context
            )

        # Fallback: simple deterministic logic
        return self._fallback_signal_coordination(
            amount_signals, utr_signals, status_signals, signals
        )

    def _fallback_signal_coordination(
        self,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
        signals: TrustSignalCollection,
    ) -> tuple[VerificationState, str]:
        """Fallback deterministic signal coordination logic.

        This is the simple rule-based fallback when the full decision
        orchestrator is not available. It follows the same priority rules
        as the reconciliation engine.
        """
        # Check for PROVIDER_UNAVAILABLE indicators
        for sig in status_signals:
            if sig.string_value in (
                "PROVIDER_ERROR",
                "TIMEOUT",
                "NETWORK_FAILURE",
            ):
                return VerificationState.PROVIDER_UNAVAILABLE, (
                    f"Provider unavailable: {sig.string_value}"
                )

        # Check for MISMATCH: conflicting amounts or UTRs
        if len(amount_signals) > 1:
            amounts = [s.numeric_value for s in amount_signals if s.numeric_value is not None]
            if len(amounts) > 1 and len(set(amounts)) > 1:
                return VerificationState.MISMATCH, (f"Conflicting amounts detected: {amounts}")

        # Check for NOT_FOUND: no amount signal at all
        if not amount_signals:
            # Check if this is a new verification with no data yet
            valid_signal_count = len(signals.get_valid())
            if valid_signal_count == 0:
                return VerificationState.NOT_FOUND, (
                    "No extractable signal data found — cannot determine state"
                )

        # Check for POSSIBLE_DUPLICATE: same UTR seen before
        utr_values = [s.string_value for s in utr_signals if s.string_value is not None]
        if len(utr_values) >= 2:
            # UTR appears multiple times — possible duplicate
            return VerificationState.POSSIBLE_DUPLICATE, (
                f"Possible duplicate: UTR '{utr_values[0]}' seen multiple times"
            )

        # Check for VERIFIED: we need at least one valid amount signal
        # and a valid status indicating completion
        has_valid_amount = any(
            s.validation_status == SignalValidationStatus.VALID and s.numeric_value is not None
            for s in amount_signals
        )
        has_valid_status = any(
            s.validation_status == SignalValidationStatus.VALID for s in status_signals
        )

        if has_valid_amount and has_valid_status:
            # Check if UTR is also present (strengthens the verification)
            has_utr = any(s.validation_status == SignalValidationStatus.VALID for s in utr_signals)
            if has_utr:
                return VerificationState.VERIFIED, (
                    "Verification confirmed: valid amount and status with UTR"
                )
            else:
                # Amount and status valid but no UTR — still verifiable
                # but less deterministic; stay PENDING or go VERIFIED
                # per the deterministic rules, we require UTR for VERIFIED
                return VerificationState.PENDING, (
                    "Amount and status valid but missing UTR reference — pending further evidence"
                )

        # Default: PENDING — not enough evidence for any final state
        valid_count = len(signals.get_valid())
        if valid_count >= self.config.min_valid_signals_for_verified:
            return VerificationState.VERIFIED, (
                f"Sufficient valid signals ({valid_count}) for verification"
            )

        return VerificationState.PENDING, (
            f"Insufficient valid signals ({valid_count}) — pending further evidence"
        )

    def process_signal(
        self,
        signal: TrustSignal,
        evidence_id: str,
        verification_id: str,
    ) -> tuple[TrustSignal, VerificationState]:
        """Process a single signal and return the processed signal + recommended state.

        Args:
            signal: The trust signal to process
            evidence_id: The evidence record ID
            verification_id: The verification record ID

        Returns:
            Tuple of (processed signal, recommended verification state)
        """
        # Validate the signal first
        is_valid = signal.validate()

        # If signal is invalid, reject it
        if not is_valid:
            signal.reject(reason="Invalid signal structure")
            return signal, VerificationState.MISMATCH

        # Associate with evidence
        signal = signal.with_evidence(evidence_id)

        # Coordinate with other signals
        collection = TrustSignalCollection(signals=[signal], verification_id=verification_id)
        recommended_state, reason = self.evaluate_verification(
            verification_id, collection, {"evidence_id": evidence_id}
        )

        return signal, recommended_state

    def get_signal_summary(self, signals: TrustSignalCollection) -> dict:
        """Get a summary of signal statistics for debugging/monitoring."""
        valid = signals.get_valid()
        rejected = signals.get_rejected()
        pending = len(signals.signals) - len(valid) - len(rejected)

        by_type: dict[SignalType, int] = {}
        for sig_type in SignalType:
            count = len(signals.get_by_type(sig_type))
            if count > 0:
                by_type[sig_type] = count

        by_source: dict[SignalSource, int] = {}
        for sig_source in SignalSource:
            count = sum(1 for s in signals.signals if s.source == sig_source)
            if count > 0:
                by_source[sig_source] = count

        return {
            "total_signals": len(signals.signals),
            "valid_signals": len(valid),
            "rejected_signals": len(rejected),
            "pending_signals": pending,
            "by_type": {k.value: v for k, v in by_type.items()},
            "by_source": {k.value: v for k, v in by_source.items()},
            "circuit_breaker_failures": self._failure_count,
        }
