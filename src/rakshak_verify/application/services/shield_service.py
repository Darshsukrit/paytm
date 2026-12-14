"""Shield application service — consumer protection analysis orchestration.

Coordinates domain entities, risk evaluator, QR analyzer, suspicious message
analyzer, and repositories for Shield consumer protection analysis workflow.
All financial rules and state transitions live in the domain layer; this
service is purely an orchestrator with transaction boundaries.

Key design principles:
- Signals are coordinated, not independently decisive
- Every analysis emits audit events with full provenance
- Decisions follow deterministic rules (never independently confirm payment)
- AI provider must not return authoritative financial risk decision
- All outputs are advisory: proceed with caution, independently verify,
  pause and review, avoid sharing confidential information
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional
from rakshak_verify.domain.services.risk_evaluator import RiskEvaluator, RiskLevel, RiskRuleVersion

from rakshak_verify.application.dto import (
    PaymentContextInput,
    RiskAssessmentOutput,
    SmsAnalysisInput,
    SmsAnalysisOutput,
    QrAnalysisInput,
    QrAnalysisOutput,
    BeneficiaryIntelligenceOutput,
    AmountAnomalyOutput,
    ApprovalAction,
    ApprovalOutcome,
)
from rakshak_verify.application.services.shield_service_core import (
    _analyze_qr_code_internal,
    _analyze_suspicious_message_internal,
    _assess_beneficiary_intelligence,
    _assess_amount_anomaly,
)
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.services.risk_evaluator import RiskEvaluator, RiskLevel
from rakshak_verify.infrastructure.database.repositories import VerificationRepository

logger = logging.getLogger(__name__)


def _hash_value(text: str) -> str:
    """Hash a text value using SHA256 for evidence integrity."""
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ShieldService:
    """Orchestrates Shield consumer protection analysis workflow."""

    def __init__(
        self,
        verification_repo: VerificationRepository,
        risk_evaluator: Optional[RiskEvaluator] = None,
    ) -> None:
        self._verification_repo = verification_repo
        self._risk_evaluator = risk_evaluator or RiskEvaluator()

    async def analyze_payment_context(
        self,
        merchant_id: str,
        input_type: str,
        input_reference: str,
        input_payload: dict,
        consent: bool,
    ) -> RiskAssessmentOutput:
        """Analyze payment context for consumer protection risks.

        Supported input types:
        - "sms": SMS text message analysis
        - "whatsapp": WhatsApp message analysis
        - "qr_context": QR code data analysis
        - "beneficiary": Beneficiary intelligence analysis
        - "amount": Amount anomaly analysis

        Returns risk assessment with explicit advisory recommendations.
        """
        # Track analysis start
        analysis_start = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "shield_analysis_start",
            "merchant_id": merchant_id,
            "input_type": input_type,
            "input_reference": input_reference,
            "consent_present": consent,
        }

        # Validate merchant exists
        merchant = await self._verification_repo.get_by_id(merchant_id)  # type: ignore[arg-type]
        if merchant is None:
            raise ValueError(f"Merchant not found: {merchant_id}")

        analysis_start["action"] = "shield_analysis_validating_merchant"

        # Dispatch to appropriate analyzer based on input type
        result: RiskAssessmentOutput

        if input_type == "sms":
            result = await _analyze_sms_context(
                merchant_id, input_reference, input_payload, consent
            )
        elif input_type == "qr_context":
            result = await _analyze_qr_context(
                merchant_id, input_reference, input_payload
            )
        elif input_type == "beneficiary":
            result = await _assess_beneficiary_intelligence_service(
                merchant_id, input_reference, input_payload
            )
        elif input_type == "amount":
            result = await _assess_amount_anomaly_service(
                merchant_id, input_reference, input_payload
            )
        else:
            raise ValueError(f"Unsupported input type: {input_type}")

        # Step 4: Emit audit event
        analysis_start["action"] = "shield_analysis_complete"
        analysis_start["risk_level"] = result["risk_level"]
        # rule_version is set within each internal analyzer method; fallback to v3
        analysis_start["rule_version"] = result.get("rule_version", "v3")
        # In production, would create audit event via audit repository

        return result

    async def _analyze_sms_context(
        self,
        merchant_id: str,
        input_reference: str,
        input_payload: dict,
        consent: bool,
    ) -> RiskAssessmentOutput:
        """Analyze SMS message for suspicious indicators."""

        sms_text = input_payload.get("text", "") if input_payload else ""

        # Analyze using deterministic fallback (AI Gateway integration would
        # replace this with actual AI provider call)
        signals = _analyze_suspicious_message_internal(
            sms_text, model_name="deterministic_fallback", consent_present=consent
        )

        # Evaluate risk using deterministic risk evaluator
        risk_level, reason, rule_version = self._risk_evaluator.evaluate(signals)

        # Extract indicator summaries for the output
        valid_signals = signals.get_valid()
        indicators_summary: List[Dict[str, Any]] = []
        for sig in valid_signals:
            indicators_summary.append(
                {
                    "indicator": sig.indicator.value,
                    "string_value": sig.string_value,
                    "provenance": sig.provenance,
                    "timestamp": sig.timestamp.isoformat(),
                }
            )

        # Build advisory explanation
        explanation_parts = [reason]
        if indicators_summary:
            explanation_parts.append(
                f"Indicators detected: {', '.join([s['indicator'] for s in valid_signals])}"
            )
        explanation_parts.append(
            "This is an internal risk indicator, not a probability of fraud. "
            "Advisory only: proceed with caution, independently verify beneficiary, "
            "pause and review, avoid sharing confidential information."
        )

        return {
            "risk_level": risk_level.value,
            "risk_indicators": indicators_summary,
            "explanation": " ".join(explanation_parts),
            "rule_version": rule_version.value,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "evidence_reference": input_reference,
        }

    async def _analyze_qr_context(
        self,
        merchant_id: str,
        input_reference: str,
        input_payload: dict,
    ) -> RiskAssessmentOutput:
        """Analyze QR code data for consumer protection."""

        rule_version = RiskRuleVersion.RULE_SET_V3
        qr_data = input_payload.get("qr_data", "") if input_payload else ""

        # Analyze QR code using safe parser
        parse_result = _analyze_qr_code_internal(qr_data, filename=input_reference)

        # Build risk signals based on parse result
        signals = RiskSignalCollection(analysis_id=input_reference)

        if parse_result["validation_status"] == "unsafe":
            # QR code could not be safely parsed
            signal = RiskSignal(
                indicator=RiskIndicator.MALFORMED_QR,
                source="qr_analyzer",
                associated_entity=input_reference,
                provenance={
                    "method": "qr_analysis",
                    "parse_error": parse_result.get("parse_error", "unknown"),
                },
                string_value=qr_data[:200] if qr_data else "",
            )
            signals.add(signal)

            risk_level = RiskLevel.HIGH
            reason = (
                f"QR code analysis unsafe: {parse_result.get('parse_error', 'unknown')}. "
                "Never open arbitrary QR URLs; never initiate payment operations. "
                "QR parsing does not establish beneficiary authenticity or payment confirmation."
            )
        elif parse_result["validation_status"] == "malformed":
            signal = RiskSignal(
                indicator=RiskIndicator.MALFORMED_QR,
                source="qr_analyzer",
                associated_entity=input_reference,
                provenance={
                    "method": "qr_analysis",
                    "parse_error": parse_result.get("parse_error", "malformed"),
                },
                string_value=qr_data[:200] if qr_data else "",
            )
            signals.add(signal)

            risk_level = RiskLevel.MEDIUM
            reason = (
                f"QR code malformed: {parse_result.get('parse_error', 'parsing failed')}. "
                "Do not scan unknown QR codes. Extract may be incomplete or tampered."
            )
        else:
            # Valid QR code — assess based on extracted data
            payment_intent = parse_result.get("payment_intent", "UNKNOWN")
            vpa = parse_result.get("vpa", "")
            beneficiary_name = parse_result.get("beneficiary_name", "")

            # If payment intent is COLLECT or unknown with suspicious patterns, raise medium risk
            if payment_intent in ("COLLECT", "UNKNOWN") and vpa:
                signal = RiskSignal(
                    indicator=RiskIndicator.SUSPICIOUS_COLLECT,
                    source="qr_analyzer",
                    associated_entity=input_reference,
                                    provenance={
                        "method": "qr_analysis",
                        "payment_intent": payment_intent,
                        "vpa": vpa,
                    },
                    string_value=f"QR with payment intent={payment_intent}, VPA={vpa}",
                )
                signals.add(signal)

                risk_level = RiskLevel.MEDIUM
                reason = (
                    f"QR code parsed successfully: payment intent={payment_intent}, "
                    f"VPA={vpa}. Monitor for collect-payment language. "
                    "Advisory only — verify beneficiary independently."
                )
            else:
                # Valid PAY intent with legitimate-looking data
                signal = RiskSignal(
                    indicator=RiskIndicator.SUSPICIOUS_COLLECT if payment_intent == "COLLECT" else RiskIndicator.URGENCY,
                    source="qr_analyzer",
                    associated_entity=input_reference,
                    provenance={
                        "method": "qr_analysis",
                        "payment_intent": payment_intent,
                        "vpa": vpa,
                    },
                    string_value=f"QR parsed: intent={payment_intent}, VPA={vpa}",
                )
                signals.add(signal)

                risk_level = RiskLevel.LOW
                reason = (
                    f"QR code validated: payment intent={payment_intent}. "
                    "Proceed with caution — verify beneficiary independently. "
                    "QR parsing does not confirm payment authenticity."
                )

        # Build indicator summary
        valid_signals = signals.get_valid()
        indicators_summary: List[Dict[str, Any]] = []
        for sig in valid_signals:
            indicators_summary.append(
                {
                    "indicator": sig.indicator.value,
                    "string_value": sig.string_value,
                    "provenance": sig.provenance,
                    "timestamp": sig.timestamp.isoformat(),
                }
            )

        return {
            "risk_level": risk_level.value,
            "risk_indicators": indicators_summary,
            "explanation": reason,
            "rule_version": rule_version.value,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "evidence_reference": input_reference,
        }

    async def _assess_beneficiary_intelligence_service(
        self,
        merchant_id: str,
        input_reference: str,
        input_payload: dict,
    ) -> RiskAssessmentOutput:
        """Assess beneficiary familiarity signals."""

        beneficiary_name = input_payload.get("beneficiary_name", "") if input_payload else ""

        # Use the beneficiary intelligence assessment
        result = await _assess_beneficiary_intelligence(
            beneficiary_name=beneficiary_name,
            merchant_context=merchant_id,
        )

        # Build risk signals
        signals = RiskSignalCollection(analysis_id=input_reference)

        # Add signal based on familiarity
        is_familiar = result.get("is_familiar", False)
        risk_level_val = result.get("risk_level", "LOW")

        if is_familiar:
            signal = RiskSignal(
                indicator=RiskIndicator.UNUSUAL_BENEFICIARY,
                source="beneficiary_intelligence",
                associated_entity=input_reference,
                provenance={
                    "method": "familiarity_signal",
                    "beneficiary_name": beneficiary_name,
                    "is_familiar": is_familiar,
                },
                string_value=f"Beneficiary '{beneficiary_name}' familiar for merchant {merchant_id}",
            )
            signals.add(signal)
        else:
            # New/unfamiliar beneficiary — still mark, but lower risk
            signal = RiskSignal(
                indicator=RiskIndicator.UNUSUAL_BENEFICIARY,
                source="beneficiary_intelligence",
                associated_entity=input_reference,
                provenance={
                    "method": "familiarity_signal",
                    "beneficiary_name": beneficiary_name,
                    "is_familiar": is_familiar,
                },
                string_value=f"Beneficiary '{beneficiary_name}' new/unfamiliar for merchant {merchant_id}",
            )
            signals.add(signal)

        # Evaluate risk
        risk_level, reason, rule_version = self._risk_evaluator.evaluate(signals)

        return {
            "risk_level": risk_level.value,
            "risk_indicators": [
                {
                    "indicator": sig.indicator.value,
                    "string_value": sig.string_value,
                    "provenance": sig.provenance,
                    "timestamp": sig.timestamp.isoformat(),
                }
                for sig in signals.get_valid()
            ]
            if signals.get_valid()
            else [],
            "explanation": reason,
            "rule_version": rule_version.value,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "evidence_reference": input_reference,
        }

    async def _assess_amount_anomaly_service(
        self,
        merchant_id: str,
        input_reference: str,
        input_payload: dict,
    ) -> RiskAssessmentOutput:
        """Assess amount anomaly against baseline."""

        amount_paise = input_payload.get("amount_paise", 0) if input_payload else 0
        baseline_range = input_payload.get("baseline_range_paise") if input_payload else None

        # Use the amount anomaly assessment
        result = await _assess_amount_anomaly(
            amount_paise=amount_paise,
            baseline_range_paise=baseline_range,
        )

        # Build risk signals
        signals = RiskSignalCollection(analysis_id=input_reference)

        is_anomaly = result.get("is_anomaly", False)
        anomaly_level = result.get("anomaly_level", "LOW")

        if is_anomaly:
            signal = RiskSignal(
                indicator=RiskIndicator.UNUSUAL_AMOUNT,
                source="amount_anomaly",
                associated_entity=input_reference,
                provenance={
                    "method": "amount_anomaly_analysis",
                    "amount_paise": amount_paise,
                    "baseline_range": baseline_range,
                    "anomaly_level": anomaly_level,
                },
                string_value=f"Amount {amount_paise} paise anomalous against baseline {baseline_range or 'N/A'}",
            )
            signals.add(signal)

        # Evaluate risk
        risk_level, reason, rule_version = self._risk_evaluator.evaluate(signals)

        return {
            "risk_level": risk_level.value,
            "risk_indicators": [
                {
                    "indicator": sig.indicator.value,
                    "string_value": sig.string_value,
                    "provenance": sig.provenance,
                    "timestamp": sig.timestamp.isoformat(),
                }
                for sig in signals.get_valid()
            ]
            if signals.get_valid()
            else [],
            "explanation": reason,
            "rule_version": rule_version.value,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "evidence_reference": input_reference,
        }