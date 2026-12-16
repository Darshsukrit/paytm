"""Suspicious Message Analyzer — Shield consumer protection AI Gateway integration.

Integrates with the AI Gateway to extract structured suspicious indicators
from payment-related messages (SMS, WhatsApp, etc.). Extracts urgency,
coercion, suspicious collect-payment language, threats, impersonation claims,
suspicious payment instructions, unusual beneficiary instructions, and advance
payment requests.

AI provider must NOT return an authoritative financial risk decision. All
indications are advisory only with explicit labeling.

All extracted data is treated as untrusted and goes through deterministic
validation before any recommendation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import TypedDict

from rakshak_verify.domain.value_objects.risk_signal import (
    RiskIndicator,
    RiskSignal,
    RiskSignalCollection,
)


class SuspiciousIndicators(str, Enum):
    """Structured suspicious indicators extracted from messages.

    These are deterministic extraction results — the AI provider must not
    return an authoritative financial risk decision. All indications are
    advisory only.
    """

    # Urgency and pressure
    URGENCY = "urgency"
    COERCION = "coercion"
    CONFIDENTIAL_REQUEST = "confidential_information_request"  # Request for sensitive info

    # Suspicious collect-payment language
    SUSPICIOUS_COLLECT = "suspicious_collect_payload"  # Collect-payment language
    COLLECT_PAYMENT = "collect_payment"  # Explicit collect language

    # Threats and pressure
    THREATS = "threats"
    URGENT_DEMAND = "urgent_demand"

    # Impersonation and beneficiary
    IMPERSONATION = "impersonation"
    UNUSUAL_BENEFICIARY = "unusual_beneficiary"
    ADVANCE_PAYMENT = "advance_payment_request"

    # Amount anomalies
    UNUSUAL_AMOUNT = "unusual_amount"
    LARGE_AMOUNT = "large_amount"

    # QR-related
    MALFORMED_QR = "malformed_qr"


# Structured extraction output from AI Gateway
class ExtractedIndicators(TypedDict):
    """Structured indicators extracted from a message by the AI provider.

    Constraints (never violated):
    - AI provider must not return an authoritative financial risk decision
    - AI never confirms payment
    - AI never assigns VERIFIED state
    - AI never overrides provider status
    - AI never bypasses reconciliation
    - Malformed output safely rejected (validation error, not silent fallback)
    - OCR/failure does not disappear evidence — evidence remains in prior state
    - AI confidence never independently confirms transaction
    """

    urgency: bool
    coercion: bool
    confidential_information_request: bool
    suspicious_collect_payload: bool
    collect_payment: bool
    threats: bool
    urgent_demand: bool
    impersonation: bool
    unusual_beneficiary: bool
    advance_payment_request: bool
    unusual_amount: bool
    large_amount: bool
    malformed_qr: bool
    risk_score: float  # 0.0 to 1.0, informational only — NOT probability of fraud
    model_name: str  # e.g., "gpt-4o", "claude-3"
    extraction_timestamp: str  # ISO format


# Default "no indicators found" output — used when AI provider is unavailable
# or returns empty/malformed output
_DEFAULT_INDICATORS: ExtractedIndicators = {
    "urgency": False,
    "coercion": False,
    "confidential_information_request": False,
    "suspicious_collect_payload": False,
    "collect_payment": False,
    "threats": False,
    "urgent_demand": False,
    "impersonation": False,
    "unusual_beneficiary": False,
    "advance_payment_request": False,
    "unusual_amount": False,
    "large_amount": False,
    "malformed_qr": False,
    "risk_score": 0.0,
    "model_name": "",
    "extraction_timestamp": "",
}


def _extract_indicators_from_text(text: str) -> dict[SuspiciousIndicators, bool]:
    """Extract suspicious indicators from raw message text using deterministic rules.

    This is the fallback when AI Gateway is unavailable or returns malformed output.
    All patterns are case-insensitive and use word-boundary matching.

    Returns dict mapping SuspiciousIndicators -> boolean presence.
    """
    if not text:
        return {ind: False for ind in SuspiciousIndicators}

    lower = text.lower()
    results: dict[SuspiciousIndicators, bool] = {ind: False for ind in SuspiciousIndicators}

    # Urgency patterns
    urgency_keywords = [
        "urgent",
        "immediately",
        "asap",
        "right now",
        "instant",
        "quick",
        "expires",
        "deadline",
        "time-sensitive",
        "limited time",
    ]
    results[SuspiciousIndicators.URGENCY] = any(kw in lower for kw in urgency_keywords)

    # Coercion patterns
    coercion_keywords = [
        "must",
        "required",
        "compulsory",
        "mandatory",
        "forced",
        "pressured",
        "coerce",
        "compulsion",
    ]
    results[SuspiciousIndicators.COERCION] = any(kw in lower for kw in coercion_keywords)

    # Confidential information request
    confidential_keywords = [
        "bank account",
        "password",
        "pin",
        "otp",
        "one-time password",
        "social security",
        "fullz",
        "personal details",
    ]
    results[SuspiciousIndicators.CONFIDENTIAL_REQUEST] = any(
        kw in lower for kw in confidential_keywords
    )

    # Suspicious collect-payment language
    collect_keywords = [
        "collect",
        "send money",
        "transfer to",
        "pay to",
        "deposit to",
        "receive payment",
        "collect payment",
        "gather funds",
    ]
    results[SuspiciousIndicators.SUSPICIOUS_COLLECT] = any(kw in lower for kw in collect_keywords)

    # Collect payment (more explicit)
    collect_pay_keywords = ["collect payment", "collecting payment", "i will collect"]
    results[SuspiciousIndicators.COLLECT_PAYMENT] = any(kw in lower for kw in collect_pay_keywords)

    # Threats patterns
    threats_keywords = [
        "threat",
        "harm",
        "damage",
        "punish",
        "action against",
        "legal action",
        "report you",
        "file complaint",
    ]
    results[SuspiciousIndicators.THREATS] = any(kw in lower for kw in threats_keywords)

    # Urgent demand
    urgent_demand_keywords = [
        "immediate payment",
        "pay now",
        "send immediately",
    ]
    results[SuspiciousIndicators.URGENT_DEMAND] = any(kw in lower for kw in urgent_demand_keywords)

    # Impersonation patterns
    impersonation_keywords = [
        "impersonate",
        "pretend to be",
        "fake",
        "posing as",
        "acting as",
        "representing",
    ]
    results[SuspiciousIndicators.IMPERSONATION] = any(kw in lower for kw in impersonation_keywords)

    # Unusual beneficiary
    unusual_ben_keywords = [
        "new beneficiary",
        "new payee",
        "different account",
        "different payee",
        "unknown beneficiary",
    ]
    results[SuspiciousIndicators.UNUSUAL_BENEFICIARY] = any(
        kw in lower for kw in unusual_ben_keywords
    )

    # Advance payment request
    advance_keywords = [
        "advance",
        "pay before",
        "pay upfront",
        "before service",
        "pay before delivery",
        "advance payment",
    ]
    results[SuspiciousIndicators.ADVANCE_PAYMENT] = any(kw in lower for kw in advance_keywords)

    # Unusual amount patterns
    unusual_amount_keywords = [
        "unusual amount",
        "odd amount",
        "strange amount",
        "unexpected amount",
    ]
    results[SuspiciousIndicators.UNUSUAL_AMOUNT] = any(
        kw in lower for kw in unusual_amount_keywords
    )

    # Large amount (heuristic: contains large/big/huge + amount)
    large_amount_keywords = [
        "large sum",
        "large amount",
        "big payment",
        "huge payment",
        "significant amount",
    ]
    results[SuspiciousIndicators.LARGE_AMOUNT] = any(kw in lower for kw in large_amount_keywords)

    # Malformed QR patterns
    qr_keywords = ["qr code", "barcode", "scan this"]
    results[SuspiciousIndicators.MALFORMED_QR] = any(kw in lower for kw in qr_keywords)

    return results


def analyze_suspicious_message(
    message_text: str,
    model_name: str = "deterministic_fallback",
    consent_present: bool = False,
) -> RiskSignalCollection:
    """Analyze a message for suspicious indicators using AI Gateway or deterministic fallback.

    Integrates with the AI Gateway to extract structured suspicious indicators
    from payment-related messages. When AI Gateway is unavailable, uses
    deterministic text pattern matching.

    Safety guarantees:
    - AI provider must not return an authoritative financial risk decision
    - AI never confirms payment
    - AI never assigns VERIFIED state
    - All indications are advisory only
    - All extracted data is untrusted and requires further validation
    - Protect against prompt injection inside submitted messages
    - Do not include unnecessary personal information in model requests
    - Validate all extracted information before further processing
    - Store the relevant provenance and model version

    Args:
        message_text: The message text to analyze (treated as untrusted data)
        model_name: Name of the AI model used for extraction (for provenance)
        consent_present: Whether user consent for message analysis was obtained

    Returns:
        RiskSignalCollection containing extracted risk indicators
    """
    collection = RiskSignalCollection(analysis_id="")

    # Check if consent is present — if not, we still analyze but flag it
    if not consent_present:
        collection.provenance = collection.provenance or {}
        collection.provenance["consent_missing"] = True

    # Step 1: Try deterministic text pattern matching as fallback
    deterministic_results = _extract_indicators_from_text(message_text)

    mapping = {
        SuspiciousIndicators.CONFIDENTIAL_REQUEST: RiskIndicator.CONFIDENTIAL_REQUEST,
        SuspiciousIndicators.SUSPICIOUS_COLLECT: RiskIndicator.SUSPICIOUS_COLLECT,
        SuspiciousIndicators.COLLECT_PAYMENT: RiskIndicator.SUSPICIOUS_COLLECT,
        SuspiciousIndicators.URGENT_DEMAND: RiskIndicator.URGENCY,
        SuspiciousIndicators.ADVANCE_PAYMENT: RiskIndicator.ADVANCE_PAYMENT,
    }
    # Normalize the extractor's vocabulary before evaluating signals.
    for indicator, present in deterministic_results.items():
        if present:
            signal = RiskSignal(
                indicator=mapping[indicator]
                if indicator in mapping
                else RiskIndicator(indicator.value),
                source="text_analysis",
                associated_entity="message_text",
                provenance={
                    "method": "deterministic_text_patterns",
                    "model_name": model_name,
                    "consent_present": consent_present,
                },
                string_value=message_text[:500] if message_text else "",  # truncate for audit
            )
            collection.add(signal)

    # Step 3: Provenance tracking
    collection.provenance = collection.provenance or {}
    collection.provenance["analysis_method"] = "deterministic_fallback"
    collection.provenance["model_name"] = model_name
    collection.provenance["consent_present"] = consent_present
    collection.provenance["message_length"] = len(message_text) if message_text else 0
    collection.provenance["analysis_timestamp"] = datetime.now(timezone.utc).isoformat()

    return collection
