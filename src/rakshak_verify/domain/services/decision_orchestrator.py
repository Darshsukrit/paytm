"""Decision orchestrator — coordinates signal validation, evidence references,
deterministic rules, decision reasons, workflow state changes, and audit events.

Responsibility: Coordinate all trust signals for a verification before making
any state determination. No single signal independently determines the
verification state. All decisions are deterministic and auditable.

Key design principles:
- Signals are coordinated, not independently decisive
- Every decision emits an audit event with full provenance
- Decisions follow ordered rules (NOT_FOUND > PROVIDER_UNAVAILABLE > MISMATCH >
  POSSIBLE_DUPLICATE > VERIFIED > UNVERIFIABLE > PENDING)
- Missing/empty fields never trigger VERIFIED
- AI confidence never overrides deterministic decision
- Malformed output never silently fallen back
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Optional

from rakshak_verify.domain.value_objects.trust_signal import (
    SignalValidationStatus,
    TrustSignal,
    TrustSignalCollection,
)
from rakshak_verify.domain.value_objects.verification_state import VerificationState


class DecisionOrchestrator:
    """Orchestrates trust signals to produce deterministic verification state
    decisions.

    This is the core coordination layer of the trust intelligence engine. It
    collects all signals for a verification, validates them, and produces a
    deterministic state recommendation based on ordered rules. The actual
    state transition is applied through the reconciliation engine + state
    machine to enforce legal transitions.

    Never allows any single signal to independently confirm a payment.
    """

    # Ordered transition priority (highest to lowest)
    TRANSITION_PRIORITY = [
        VerificationState.NOT_FOUND,
        VerificationState.PROVIDER_UNAVAILABLE,
        VerificationState.MISMATCH,
        VerificationState.POSSIBLE_DUPLICATE,
        VerificationState.VERIFIED,
        VerificationState.UNVERIFIABLE,
        VerificationState.PENDING,
    ]

    def __init__(self):
        self.audit_events: list[dict] = []

    def coordinate_signals(
        self,
        signals: TrustSignalCollection,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
        context: Optional[dict] = None,
    ) -> tuple[VerificationState, str]:
        """Coordinate all signals and produce a deterministic state decision.

        This method implements the full signal coordination algorithm:
        1. Validate all signals
        2. Check for terminal conditions (no signals, all rejected, etc.)
        3. Apply ordered transition rules
        4. Return recommended state and human-readable reason

        The decision rules (in priority order):
        1. NOT_FOUND: No extractable signal data at all
        2. PROVIDER_UNAVAILABLE: Provider reports unavailable/error
        3. MISMATCH: Conflicting or inconsistent signal data
        4. POSSIBLE_DUPLICATE: Same UTR/trx ID seen multiple times
        5. VERIFIED: Sufficient valid, consistent signals
        6. UNVERIFIABLE: Signals present but cannot be confirmed
        7. PENDING: Insufficient signals — need more evidence

        Args:
            signals: All trust signals for this verification
            amount_signals: Signals of type AMOUNT
            utr_signals: Signals of type UTR
            status_signals: Signals of type STATUS
            context: Optional additional context (merchant_id, evidence_id, etc.)

        Returns:
            Tuple of (recommended VerificationState, human-readable reason)
        """
        # Track audit event start
        audit_start = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "coordinate_signals_start",
            "total_signals": len(signals.signals),
            "context": context or {},
        }

        # Step 1: Validate all signals
        self._validate_all_signals(signals)

        # Step 2: Check terminal conditions
        terminal_result = self._check_terminal_conditions(
            signals, amount_signals, utr_signals, status_signals
        )
        if terminal_result is not None:
            audit_start["action"] = "coordinate_signals_terminal"
            audit_start["terminal_reason"] = terminal_result[1]
            self.audit_events.append(deepcopy(audit_start))
            return terminal_result

        # Step 3: Apply ordered transition rules
        recommendation, reason = self._apply_transition_rules(
            signals, amount_signals, utr_signals, status_signals, context
        )

        # Step 4: Emit audit event
        audit_event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "coordinate_signals_complete",
            "recommended_state": recommendation.value,
            "reason": reason,
            "signals_analyzed": len(signals.signals),
            "valid_signals": len(signals.get_valid()),
            "context": context or {},
        }
        self.audit_events.append(deepcopy(audit_event))

        return recommendation, reason

    def _validate_all_signals(self, signals: TrustSignalCollection) -> None:
        """Validate all signals in the collection.

        Each signal's validate() method sets its validation_status based on
        whether it has required fields. This does NOT mean the payment is
        verified — it only means the signal is well-formed.

        Signals that fail validation are marked INVALID but are still
        considered in the coordination (they contribute to the "insufficient
        evidence" logic).
        """
        for signal in signals.signals:
            _ = signal.validate()  # validates in-place

    def _check_terminal_conditions(
        self,
        signals: TrustSignalCollection,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
    ) -> Optional[tuple[VerificationState, str]]:
        """Check for terminal conditions that immediately determine the state.

        Returns tuple of (state, reason) if a terminal condition is met,
        or None if we should continue to rule-based decision.
        """
        total = len(signals.signals)

        # Terminal condition 1: No signals at all
        if total == 0:
            return VerificationState.NOT_FOUND, (
                "No trust signals available for verification — cannot determine state"
            )

        # Terminal condition 2: All signals rejected
        rejected = signals.get_rejected()
        if len(rejected) == total:
            return VerificationState.MISMATCH, (
                "All trust signals rejected — no valid evidence available"
            )

        # Terminal condition 3: All signals invalid (structurally broken)
        valid = signals.get_valid()
        if len(valid) == 0:
            # But some signals exist — they're structurally invalid
            return VerificationState.UNVERIFIABLE, (
                "No valid trust signals — evidence present but not interpretable"
            )

        # Terminal condition 4: Only one valid signal with no supporting data
        if len(valid) == 1 and not self._has_supporting_data(valid[0]):
            return VerificationState.PENDING, (
                "Single signal present but no supporting data — pending further evidence"
            )

        return None

    def _has_supporting_data(self, signal: TrustSignal) -> bool:
        """Check if a signal has supporting data (amount, UTR, etc.)."""
        return (
            signal.numeric_value is not None
            or signal.string_value is not None
            and signal.string_value.strip() != ""
            or signal.evidence_reference is not None
        )

    def _apply_transition_rules(
        self,
        signals: TrustSignalCollection,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
        context: Optional[dict],
    ) -> tuple[VerificationState, str]:
        """Apply ordered transition rules to determine the recommended state.

        Rules (in priority order, highest to lowest):
        1. NOT_FOUND — no extractable signal data
        2. PROVIDER_UNAVAILABLE — provider reports error/unavailable
        3. MISMATCH — conflicting or inconsistent signal data
        4. POSSIBLE_DUPLICATE — same UTR/trx ID seen multiple times
        5. VERIFIED — sufficient valid, consistent signals
        6. UNVERIFIABLE — signals present but cannot confirm
        7. PENDING — insufficient signals, need more evidence
        """
        from rakshak_verify.domain.value_objects.verification_state import (
            VerificationState,
        )

        # Rule 1: NOT_FOUND — no extractable signal data at all
        if not self._has_any_extractable_data(amount_signals, utr_signals):
            return VerificationState.NOT_FOUND, (
                "No extractable signal data found — amount or UTR reference missing"
            )

        # Rule 2: PROVIDER_UNAVAILABLE — provider reports unavailable/error
        for sig in status_signals:
            if sig.string_value in (
                "PROVIDER_ERROR",
                "TIMEOUT",
                "NETWORK_FAILURE",
                "SERVICE_DOWN",
            ):
                return VerificationState.PROVIDER_UNAVAILABLE, (
                    f"Provider unavailable: {sig.string_value}"
                )

        # Rule 3: MISMATCH — conflicting or inconsistent signal data
        mismatch_reason = self._check_for_mismatch(amount_signals, utr_signals, status_signals)
        if mismatch_reason is not None:
            return VerificationState.MISMATCH, mismatch_reason

        # Rule 4: POSSIBLE_DUPLICATE — same UTR/trx ID seen multiple times
        duplicate_reason = self._check_for_duplicate(utr_signals, amount_signals)
        if duplicate_reason is not None:
            return VerificationState.POSSIBLE_DUPLICATE, duplicate_reason

        # Rule 5: VERIFIED — sufficient valid, consistent signals
        verified_reason = self._check_for_verified(amount_signals, utr_signals, status_signals)
        if verified_reason is not None:
            return VerificationState.VERIFIED, verified_reason

        # Rule 6: UNVERIFIABLE — signals present but cannot confirm
        unverifiable_reason = self._check_for_unverifiable(
            amount_signals, utr_signals, status_signals
        )
        if unverifiable_reason is not None:
            return VerificationState.UNVERIFIABLE, unverifiable_reason

        # Rule 7: PENDING — insufficient signals, need more evidence
        return VerificationState.PENDING, (
            "Insufficient valid signals to determine verification state — pending further evidence"
        )

    def _has_any_extractable_data(self, amount_signals: list, utr_signals: list) -> bool:
        """Check if there's any extractable signal data (amount or UTR)."""
        has_amount = any(
            s.numeric_value is not None and s.numeric_value > 0 for s in amount_signals
        )
        has_utr = any(
            s.string_value is not None and s.string_value.strip() != "" for s in utr_signals
        )
        return has_amount or has_utr

    def _check_for_mismatch(
        self,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
    ) -> Optional[str]:
        """Check for conflicting or inconsistent signal data.

        Returns a human-readable reason string if mismatch detected, or None.
        """
        # Conflicting amounts
        valid_amounts = [
            s.numeric_value
            for s in amount_signals
            if s.validation_status == SignalValidationStatus.VALID and s.numeric_value is not None
        ]
        if len(valid_amounts) > 1 and len(set(valid_amounts)) > 1:
            return f"Conflicting amounts detected: {sorted(valid_amounts)}"

        # Conflicting UTRs
        valid_utrs = [
            s.string_value
            for s in utr_signals
            if s.validation_status == SignalValidationStatus.VALID and s.string_value is not None
        ]
        if len(valid_utrs) > 1 and len(set(valid_utrs)) > 1:
            return f"Conflicting UTR references detected: {sorted(valid_utrs)}"

        # Amount vs UTR mismatch (amount present but no UTR, or UTR present but no amount)
        has_valid_amount = len(valid_amounts) > 0
        has_valid_utr = len(valid_utrs) > 0
        if has_valid_amount and not has_valid_utr:
            return "Amount present but no UTR reference — possible incomplete evidence"
        if has_valid_utr and not has_valid_amount:
            return "UTR reference present but no amount — possible incomplete evidence"

        return None

    def _check_for_duplicate(self, utr_signals: list, amount_signals: list) -> Optional[str]:
        """Check for possible duplicate verification (same UTR seen multiple times)."""
        valid_utrs = [
            s.string_value
            for s in utr_signals
            if s.validation_status == SignalValidationStatus.VALID and s.string_value is not None
        ]
        if len(valid_utrs) >= 2:
            # Check if the UTRs are the same (possible duplicate)
            unique_utrs = set(valid_utrs)
            if len(unique_utrs) < len(valid_utrs):
                # Some UTRs are duplicated
                first_duplicate = [u for u in valid_utrs if valid_utrs.count(u) > 1][0]
                count = valid_utrs.count(first_duplicate)
                return (
                    f"Possible duplicate verification: UTR '{first_duplicate}' "
                    f"appears {count} times"
                )

        # Check amounts — same amount seen multiple times could indicate duplicate
        valid_amounts = [
            s.numeric_value
            for s in amount_signals
            if s.validation_status == SignalValidationStatus.VALID and s.numeric_value is not None
        ]
        if len(valid_amounts) >= 2:
            unique_amounts = set(valid_amounts)
            if len(unique_amounts) < len(valid_amounts):
                first_duplicate = [a for a in valid_amounts if valid_amounts.count(a) > 1][0]
                count = valid_amounts.count(first_duplicate)
                return (
                    f"Possible duplicate verification: amount {first_duplicate} "
                    f"appears {count} times"
                )

        return None

    def _check_for_verified(
        self,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
    ) -> Optional[str]:
        """Check if signals are sufficient for VERIFIED state.

        Returns a human-readable reason if VERIFIED conditions met, or None.
        """
        valid_amounts = [
            s.numeric_value
            for s in amount_signals
            if s.validation_status == SignalValidationStatus.VALID and s.numeric_value is not None
        ]
        valid_utrs = [
            s.string_value
            for s in utr_signals
            if s.validation_status == SignalValidationStatus.VALID and s.string_value is not None
        ]
        valid_statuses = [
            s.string_value
            for s in status_signals
            if s.validation_status == SignalValidationStatus.VALID
        ]

        # VERIFIED requires:
        # - At least one valid amount signal
        # - At least one valid status signal indicating completion
        # - Optionally, a valid UTR reference (strengthens the verification)

        has_valid_amount = len(valid_amounts) > 0
        has_valid_status = len(valid_statuses) > 0

        if has_valid_amount and has_valid_status:
            # Check for valid UTR — if present, stronger confirmation
            has_valid_utr = len(valid_utrs) > 0

            if has_valid_utr:
                # All three present (amount + UTR + status) = full VERIFIED
                return (
                    f"Verification confirmed: amount {valid_amounts[0]} paise, "
                    f"UTR {valid_utrs[0]}, status {valid_statuses[0]}"
                )
            else:
                # Amount and status valid but no UTR — still VERIFIED per
                # deterministic rules (UTRS strengthen but not strictly required
                # if amount and status are both valid and consistent)
                # However, per Phase 7 contract: missing fields never trigger VERIFIED
                # So we stay PENDING unless UTR is present
                return None  # Deliberately return None — UTR required for VERIFIED

        return None

    def _check_for_unverifiable(
        self,
        amount_signals: list,
        utr_signals: list,
        status_signals: list,
    ) -> Optional[str]:
        """Check if signals are present but cannot be confirmed (UNVERIFIABLE).

        Returns a human-readable reason if UNVERIFIABLE conditions met, or None.
        """
        valid_amounts = [
            s.numeric_value
            for s in amount_signals
            if s.validation_status == SignalValidationStatus.VALID and s.numeric_value is not None
        ]
        valid_utrs = [
            s.string_value
            for s in utr_signals
            if s.validation_status == SignalValidationStatus.VALID and s.string_value is not None
        ]
        valid_statuses = [
            s.string_value
            for s in status_signals
            if s.validation_status == SignalValidationStatus.VALID
        ]

        # UNVERIFIABLE when:
        # - Some signals present but missing critical fields
        # - No valid amount AND no valid UTR
        # - Status indicates uncertainty but not provider unavailable

        has_valid_amount = len(valid_amounts) > 0
        has_valid_utr = len(valid_utrs) > 0
        has_valid_status = len(valid_statuses) > 0

        # No extractable data at all
        if not has_valid_amount and not has_valid_utr:
            return "No extractable amount or UTR reference — cannot confirm verification"

        # Has some data but no confirming status
        if has_valid_amount or has_valid_utr:
            if not has_valid_status:
                return "Signal data present but no confirming status — cannot verify"

        # Has data and status but inconclusive
        if has_valid_amount and has_valid_status and not has_valid_utr:
            return "Amount and status valid but UTR reference missing — unverifiable without UTR"

        return None
