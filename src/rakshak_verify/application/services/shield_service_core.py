"""Shield core service — internal helper functions for analysis workflow.

Contains the internal analysis functions used by the Shield application service.
These are not API-facing; they are orchestration helpers.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional


def _analyze_qr_code_internal(qr_data: str, filename: Optional[str] = None) -> Dict[str, Any]:
    """Internal QR code analysis — used by Shield service.

    Safety guarantees (same as public analyze_qr_code):
    - Never opens arbitrary QR URLs
    - Never initiates payment operations
    - Malformed/suspicious QR data → UNSAFE/MALFORMED status, not silently accepted
    - All extracted data is untrusted and requires further validation
    - QR parsing does not establish beneficiary authenticity or payment confirmation
    """
    from rakshak_verify.domain.services.qr_analyzer import analyze_qr_code

    return analyze_qr_code(qr_data, filename)


def _analyze_suspicious_message_internal(
    message_text: str,
    model_name: str = "deterministic_fallback",
    consent_present: bool = False,
) -> "RiskSignalCollection":
    """Internal suspicious message analysis — used by Shield service.

    Uses deterministic fallback when AI Gateway is unavailable.
    AI Gateway integration would replace this with actual provider call.
    """
    from rakshak_verify.domain.services.suspicious_message_analyzer import (
        analyze_suspicious_message,
    )

    return analyze_suspicious_message(message_text, model_name, consent_present)


def _assess_beneficiary_intelligence(
    *,
    beneficiary_name: str,
    merchant_context: str,
) -> Dict[str, Any]:
    """Assess beneficiary familiarity signals.

    Returns dict with:
    - is_familiar: Whether beneficiary is previously seen for this merchant
    - risk_level: LOW | MEDIUM | HIGH | INSUFFICIENT_INFORMATION
    - explanation: Human-readable explanation
    - familiarity_signals: List of signals (e.g., "previously_seen", "new_beneficiary")
    """
    # Deterministic baseline: new beneficiary → not familiar
    # In production, this would check against a database of previously seen beneficiaries
    # for the given merchant, with explicit user permission.

    # For now, use rule-based assessment:
    # - Empty/whitespace name → insufficient information
    # - Common Indian beneficiary patterns (simple check)
    # - Otherwise → new/unknown

    name_stripped = beneficiary_name.strip()

    if not name_stripped:
        return {
            "is_familiar": False,
            "risk_level": "INSUFFICIENT_INFORMATION",
            "explanation": "No beneficiary name provided — cannot assess familiarity",
            "familiarity_signals": ["no_name_provided"],
        }

    # Check against known patterns (very baseline)
    # Common patterns that might be "familiar" = previously seen beneficiaries
    # This is a placeholder — real implementation would query a beneficiary tracking table
    common_indicators = ["", " ", "Self", "Self Account"]

    if name_stripped in common_indicators or name_stripped.lower() in ["me", "my account"]:
        return {
            "is_familiar": True,
            "risk_level": "LOW",
            "explanation": f"Beneficiary '{beneficiary_name}' appears to be self-account — low risk",
            "familiarity_signals": ["self_account", "previously_seen"],
        }

    # New beneficiary — mark as unfamiliar but not necessarily high risk
    # (without baseline data, cannot determine if truly suspicious)
    return {
        "is_familiar": False,
        "risk_level": "MEDIUM",
        "explanation": f"Beneficiary '{beneficiary_name}' is new/unfamiliar — verify beneficiary independently",
        "familiarity_signals": ["new_beneficiary"],
    }


def _assess_amount_anomaly(
    *,
    amount_paise: int,
    baseline_range_paise: Optional[str],
) -> Dict[str, Any]:
    """Assess amount anomaly against baseline.

    Returns dict with:
    - is_anomaly: Whether amount deviates from baseline
    - anomaly_level: "LOW" | "MEDIUM" | "HIGH" | "INSUFFICIENT_DATA"
    - explanation: Deterministic explanation
    - baseline_range_paise: The baseline range used for comparison
    """
    # Baseline analysis using deterministic rules

    # If no baseline provided, cannot determine anomaly
    if not baseline_range_paise:
        return {
            "is_anomaly": False,
            "anomaly_level": "INSUFFICIENT_DATA",
            "explanation": "No baseline range provided — cannot determine if amount is anomalous",
            "baseline_range_paise": None,
        }

    # Parse baseline range (format: "500-800" or "500")
    try:
        if "-" in baseline_range_paise:
            parts = baseline_range_paise.split("-")
            baseline_min = int(parts[0].strip())
            baseline_max = int(parts[1].strip())
        else:
            baseline_min = int(baseline_range_paise.strip())
            baseline_max = baseline_min  # Single value baseline

        # Check if amount is outside baseline range
        is_anomaly = amount_paise < baseline_min or amount_paise > baseline_max

        if not is_anomaly:
            # Within baseline — check how close to edges
            distance_to_min = amount_paise - baseline_min
            distance_to_max = baseline_max - amount_paise
            if distance_to_min <= 0.1 * (baseline_max - baseline_min) or distance_to_max <= 0.1 * (baseline_max - baseline_min):
                anomaly_level = "LOW"  # Close to edge, but within range
            else:
                anomaly_level = "LOW"
        else:
            # Amount is anomalous
            deviation = max(
                amount_paise - baseline_max,
                baseline_min - amount_paise,
            )
            range_width = baseline_max - baseline_min

            # Heuristic: larger deviation → higher anomaly level
            if range_width > 0:
                deviation_ratio = deviation / range_width
            else:
                deviation_ratio = 1.0

            if deviation_ratio >= 0.5:
                anomaly_level = "HIGH"
            elif deviation_ratio >= 0.25:
                anomaly_level = "MEDIUM"
            else:
                anomaly_level = "LOW"

        return {
            "is_anomaly": is_anomaly,
            "anomaly_level": anomaly_level,
            "explanation": (
                f"Amount {amount_paise} paise {'within' if not is_anomaly else 'outside'} "
                f"baseline range {baseline_range_paise} paise. "
                f"Anomaly level: {anomaly_level}. "
                "Do not label every large transaction fraudulent; do not invent historical averages. "
                "Record baseline source and evaluation inputs."
            ),
            "baseline_range_paise": baseline_range_paise,
        }

    except (ValueError, TypeError) as exc:
        return {
            "is_anomaly": False,
            "anomaly_level": "INSUFFICIENT_DATA",
            "explanation": f"Invalid baseline range format: {baseline_range_paise}. Error: {exc}",
            "baseline_range_paise": baseline_range_paise,
        }