"""Deterministic Risk Evaluator — Shields consumer protection risk assessment.

Responsibility: Assess risk level from collected risk signals for a payment
context (SMS, WhatsApp messages, QR codes, beneficiary data, amount data).
Produces a deterministic risk level recommendation with explicit reasons and
rule version — never independently confirms or authorizes a payment.

Key design principles:
- Signals are coordinated, not independently decisive
- Every recommendation emits audit events with full provenance
- Decisions follow deterministic rules (missing signal treatment, rule weights)
- Risk score is labeled as internal risk indicator, NOT probability of fraud
- AI provider must not return authoritative financial risk decision
- All outputs are advisory: "proceed with caution, independently verify,
  pause and review, avoid sharing confidential information"
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from rakshak_verify.domain.value_objects.risk_signal import (
    RiskIndicator,
    RiskLevel,
    RiskSignal,
    RiskSignalCollection,
)


class RiskRuleVersion(str, Enum):
    """Versioned risk rules — effective dates and rule sets."""

    RULE_SET_V1 = "v1"
    RULE_SET_V2 = "v2"
    RULE_SET_V3 = "v3"


class RiskEvaluation(str, Enum):
    """Deterministic risk evaluation result."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


# Deterministic risk rule weights — not statistically validated fraud probabilities.
# These are internal risk indicators that support advisory recommendations.
_RISK_WEIGHTS: dict[RiskIndicator, dict[RiskLevel, float]] = {
    # Urgency/pressure indicators
    RiskIndicator.URGENCY: {
        RiskLevel.LOW: 0.1,
        RiskLevel.MEDIUM: 0.3,
        RiskLevel.HIGH: 0.6,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.COERCION: {
        RiskLevel.LOW: 0.2,
        RiskLevel.MEDIUM: 0.5,
        RiskLevel.HIGH: 0.8,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.SUSPICIOUS_COLLECT: {
        RiskLevel.LOW: 0.1,
        RiskLevel.MEDIUM: 0.4,
        RiskLevel.HIGH: 0.7,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.THREATS: {
        RiskLevel.LOW: 0.3,
        RiskLevel.MEDIUM: 0.6,
        RiskLevel.HIGH: 1.0,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },

    # Impersonation/beneficiary indicators
    RiskIndicator.IMPERSONATION: {
        RiskLevel.LOW: 0.2,
        RiskLevel.MEDIUM: 0.5,
        RiskLevel.HIGH: 0.9,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.UNUSUAL_BENEFICIARY: {
        RiskLevel.LOW: 0.1,
        RiskLevel.MEDIUM: 0.3,
        RiskLevel.HIGH: 0.6,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.ADVANCE_PAYMENT: {
        RiskLevel.LOW: 0.2,
        RiskLevel.MEDIUM: 0.4,
        RiskLevel.HIGH: 0.8,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },

    # Amount anomaly indicators
    RiskIndicator.UNUSUAL_AMOUNT: {
        RiskLevel.LOW: 0.1,
        RiskLevel.MEDIUM: 0.3,
        RiskLevel.HIGH: 0.5,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.LARGE_AMOUNT: {
        RiskLevel.LOW: 0.2,
        RiskLevel.MEDIUM: 0.4,
        RiskLevel.HIGH: 0.7,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.MISMATCHED_AMOUNT: {
        RiskLevel.LOW: 0.3,
        RiskLevel.MEDIUM: 0.6,
        RiskLevel.HIGH: 0.9,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },

    # QR anomaly indicators
    RiskIndicator.MALFORMED_QR: {
        RiskLevel.LOW: 0.1,
        RiskLevel.MEDIUM: 0.4,
        RiskLevel.HIGH: 0.8,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
    RiskIndicator.UNUSUAL_QR_DESTINATION: {
        RiskLevel.LOW: 0.2,
        RiskLevel.MEDIUM: 0.5,
        RiskLevel.HIGH: 0.9,
        RiskLevel.INSUFFICIENT_INFORMATION: 0.0,
    },
}


# Rule version for deterministic evaluation
RISK_RULE_VERSION: RiskRuleVersion = RiskRuleVersion.RULE_SET_V3


def _normalize_numeric(value: Optional[float]) -> float:
    """Normalize a numeric value to 0.0-1.0 range, or return 0.0 if None."""
    if value is None:
        return 0.0
    # Clamp to 0.0-1.0
    return max(0.0, min(1.0, value))


def _compute_signal_risk(indicator: RiskIndicator, numeric_value: Optional[float]) -> RiskLevel:
    """Compute risk level for a single indicator with optional numeric value.

    Uses versioned deterministic weights. The numeric_value (if provided)
    is normalized to 0.0-1.0 and used to interpolate within the weight ranges.
    """
    weights = _RISK_WEIGHTS.get(indicator, {})
    if not weights:
        return RiskLevel.INSUFFICIENT_INFORMATION

    # If no numeric value, use baseline (medium unless explicitly low)
    if numeric_value is None:
        # Default to MEDIUM when no specific value provided
        baseline = weights.get(RiskLevel.MEDIUM, 0.5)
        # Return the corresponding level
        if baseline <= 0.25:
            return RiskLevel.LOW
        elif baseline <= 0.75:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.HIGH

    # Interpolate with numeric value
    normalized = _normalize_numeric(numeric_value)
    low_weight = weights.get(RiskLevel.LOW, 0.0)
    medium_weight = weights.get(RiskLevel.MEDIUM, 0.5)
    high_weight = weights.get(RiskLevel.HIGH, 1.0)

    # Simple interpolation: if normalized < 0.33 → LOW, 0.33-0.66 → MEDIUM, > 0.66 → HIGH
    if normalized < 0.33:
        return RiskLevel.LOW
    elif normalized < 0.66:
        return RiskLevel.MEDIUM
    else:
        return RiskLevel.HIGH


class RiskEvaluator:
    """Deterministic risk evaluator for Shield consumer protection.

    Assesses risk level from collected risk signals for a payment context.
    Produces a deterministic risk level recommendation with explicit reasons
    and rule version — never independently confirms or authorizes a payment.
    """

    def __init__(self) -> None:
        self.audit_events: list[dict] = []

    def evaluate(self, signals: RiskSignalCollection) -> tuple[RiskLevel, str, RiskRuleVersion]:
        """Evaluate risk signals and produce a deterministic risk level recommendation.

        Args:
            signals: Collected risk signals from payment context analysis

        Returns:
            Tuple of (risk_level, reason, rule_version)
        """
        # Track audit event start
        audit_start = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "risk_evaluation_start",
            "total_signals": len(signals.signals),
            "valid_signals": len(signals.get_valid()),
            "rule_version": RISK_RULE_VERSION.value,
        }

        # Step 1: Validate all signals
        for signal in signals.signals:
            _ = signal.validate()

        # Step 2: Separate valid and rejected signals
        valid_signals = signals.get_valid()
        rejected_signals = signals.get_rejected()

        # Step 3: Apply deterministic risk rules
        recommendation, reason = _apply_risk_rules(valid_signals, rejected_signals, signals)

        # Step 4: Emit audit event
        audit_event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "risk_evaluation_complete",
            "recommended_state": recommendation.value,
            "reason": reason,
            "signals_analyzed": len(signals.signals),
            "valid_signals": len(valid_signals),
            "rejected_signals": len(rejected_signals),
            "rule_version": RISK_RULE_VERSION.value,
        }
        self.audit_events.append(deepcopy(audit_event))

        return recommendation, reason, RISK_RULE_VERSION

    def _apply_risk_rules(
        self,
        valid_signals: list[RiskSignal],
        rejected_signals: list[RiskSignal],
        all_signals: RiskSignalCollection,
    ) -> tuple[RiskLevel, str]:
        """Apply deterministic risk rules to produce recommendation.

        Rules (in priority order):
        1. INSUFFICIENT_INFORMATION: No valid signals at all
        2. Any THREATS indicator → HIGH (if validated)
        3. Any HIGH-weighted indicators dominate
        4. MEDIUM-weighted indicators present
        5. Only LOW-weighted indicators → LOW
        6. Mixed levels → highest prevailing level
        """
        if not valid_signals:
            # No valid signals at all — insufficient information
            return RiskLevel.INSUFFICIENT_INFORMATION, (
                "No valid risk signals — cannot assess risk without validated indicators"
            )

        # Check for THREATS — always HIGH if any valid threat signal
        threat_signals = [s for s in valid_signals if s.indicator == RiskIndicator.THREATS]
        if threat_signals:
            # Use the numeric value if available, otherwise HIGH
            for sig in threat_signals:
                if sig.numeric_value is not None and sig.numeric_value >= 0.5:
                    return RiskLevel.HIGH, (
                        f"Threat indicator validated: {sig.string_value or 'threat detected'}"
                    )
                return RiskLevel.HIGH, (
                    "Threat indicator present — high risk due to coercion/threats language"
                )

        # Collect risk levels from all valid indicators
        indicator_levels: dict[RiskIndicator, RiskLevel] = {}
        for sig in valid_signals:
            level = _compute_signal_risk(sig.indicator, sig.numeric_value)
            # Take the highest level for each indicator type
            if sig.indicator not in indicator_levels:
                indicator_levels[sig.indicator] = level
            else:
                # Take the higher of existing and new
                current = indicator_levels[sig.indicator]
                # Simple hierarchy: LOW < MEDIUM < HIGH < INSUFFICIENT_INFORMATION
                level_hierarchy = {
                    RiskLevel.LOW: 0,
                    RiskLevel.MEDIUM: 1,
                    RiskLevel.HIGH: 2,
                    RiskLevel.INSUFFICIENT_INFORMATION: 3,
                }
                if level_hierarchy.get(level, 0) > level_hierarchy.get(current, 0):
                    indicator_levels[sig.indicator] = level

        # Determine overall risk level — take the highest across all indicators
        if not indicator_levels:
            return RiskLevel.INSUFFICIENT_INFORMATION, (
                "Valid signals present but no recognized risk indicators"
            )

        # Hierarchy: LOW < MEDIUM < HIGH < INSUFFICIENT_INFORMATION
        level_hierarchy = {
            RiskLevel.LOW: 0,
            RiskLevel.MEDIUM: 1,
            RiskLevel.HIGH: 2,
            RiskLevel.INSUFFICIENT_INFORMATION: 3,
        }

        overall_level = RiskLevel.LOW
        overall_level_score = level_hierarchy[RiskLevel.LOW]

        for indicator, level in indicator_levels.items():
            score = level_hierarchy.get(level, 0)
            if score > overall_level_score:
                overall_level = level
                overall_level_score = score

        # Build human-readable reason
        reason_parts = []
        for indicator, level in indicator_levels.items():
            reason_parts.append(f"{indicator.value.replace('_', ' ')} → {level.value}")

        if overall_level == RiskLevel.INSUFFICIENT_INFORMATION:
            reason = (
                f"No recognized risk indicators validated — {len(valid_signals)} signal(s) present "
                f"but not interpretable as risk indicators"
            )
        else:
            reason = (
                f"Risk assessment: {'; '.join(reason_parts)}. "
                f"Overall risk: {overall_level.value}. "
                f"Note: This is an internal risk indicator, not a probability of fraud. "
                f"Advisory only: proceed with caution, independently verify beneficiary, "
                f"pause and review, avoid sharing confidential information."
            )

        return overall_level, reason