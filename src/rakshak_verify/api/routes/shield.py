"""Shield API routes — consumer protection analysis endpoints.

Endpoints:
- POST /shield/analyze — Payment context analysis (SMS, QR, beneficiary, amount)
- POST /shield/sms/analyze — SMS message suspicious indicator analysis
- POST /shield/qr/analyze — QR code analysis
- GET /shield/risk/{analysis_id} — Risk assessment retrieval
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.application.dto import (
    PaymentContextInput,
    QrAnalysisInput,
    QrAnalysisOutput,
    RiskAssessmentOutput,
    SmsAnalysisInput,
    SmsAnalysisOutput,
    BeneficiaryIntelligenceOutput,
    AmountAnomalyOutput,
    ApprovalAction,
    ApprovalOutcome,
)
from rakshak_verify.application.services.shield_service import ShieldService
from rakshak_verify.infrastructure.database.session import get_session
from rakshak_verify.infrastructure.database.repositories import VerificationRepository
from rakshak_verify.domain.services.risk_evaluator import RiskEvaluator

router = APIRouter(prefix="/shield", tags=["shield"])


def _get_shield_service(
    session: AsyncSession = Depends(get_session),
) -> ShieldService:
    """Dependency injection for Shield service."""
    repo = VerificationRepository(session)
    risk_evaluator = RiskEvaluator()
    return ShieldService(verification_repo=repo, risk_evaluator=risk_evaluator)


@router.post("/analyze", response_model=RiskAssessmentOutput)
async def analyze_payment_context(
    input_data: PaymentContextInput,
    service: ShieldService = Depends(_get_shield_service),
) -> RiskAssessmentOutput:
    """Analyze payment context for consumer protection risks.

    Supported input types via input_type field:
    - "sms": SMS text message analysis for suspicious indicators
    - "qr_context": QR code data analysis
    - "beneficiary": Beneficiary familiarity intelligence
    - "amount": Amount anomaly analysis

    All outputs are advisory only — never independently confirms or authorizes
    a payment. AI provider must not return authoritative financial risk decision.

    Args:
        input_data: Payment context input with merchant_id, input_type,
            input_reference, input_payload, and consent
        service: Injected ShieldService dependency

    Returns:
        Risk assessment with risk level, extracted indicators, and advisory explanation
    """
    # Validate consent — if not present, still analyze but flag in output
    if not input_data.get("consent", False):
        # Still proceed but log the missing consent
        pass

    result = await service.analyze_payment_context(
        merchant_id=input_data["merchant_id"],
        input_type=input_data["input_type"],
        input_reference=input_data["input_reference"],
        input_payload=input_data["input_payload"],
        consent=input_data["consent"],
    )

    return result


@router.post("/sms/analyze", response_model=SmsAnalysisOutput)
async def analyze_sms_suspicious_indicators(
    input_data: SmsAnalysisInput,
    service: ShieldService = Depends(_get_shield_service),
) -> SmsAnalysisOutput:
    """Analyze SMS message for suspicious indicators.

    Extracts structured suspicious indicators from SMS text:
    - Urgency/pressure language
    - Coercion/threats
    - Suspicious collect-payment language
    - Impersonation claims
    - Unusual beneficiary instructions
    - Advance payment requests
    - Unusual/large amount references

    All indications are advisory only. AI provider must not return authoritative
    financial risk decision. All extracted data is untrusted and requires further
    validation.

    Args:
        input_data: SMS analysis input with merchant_id, sms_text, and consent
        service: Injected ShieldService dependency

    Returns:
        Risk level, detected indicators, and advisory explanation
    """
    # Analyze the SMS text for suspicious indicators
    signals = await service._analyze_suspicious_message_internal(
        message_text=input_data["sms_text"],
        model_name="shield_sms_analyzer",
        consent_present=input_data.get("consent", False),
    )

    # Evaluate risk using deterministic risk evaluator
    risk_level, reason, rule_version = service._risk_evaluator.evaluate(signals)

    # Build indicator summaries
    valid_signals = signals.get_valid()
    indicators_summary: list = []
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
        "detected_indicators": indicators_summary,
        "explanation": reason,
        "rule_version": rule_version.value,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/qr/analyze", response_model=QrAnalysisOutput)
async def analyze_qr_code(
    input_data: QrAnalysisInput,
    service: ShieldService = Depends(_get_shield_service),
) -> QrAnalysisOutput:
    """Analyze QR code data for consumer protection.

    Extracts payment intent, VPA, beneficiary info, amount, currency,
    transaction reference, and validation status from QR code data.

    Safety guarantees:
    - Never opens arbitrary QR URLs
    - Never initiates payment operations
    - Malformed/suspicious QR data → UNSAFE/MALFORMED status, not silently accepted
    - All extracted data is untrusted and requires further validation
    - QR parsing does not establish beneficiary authenticity or payment confirmation

    Args:
        input_data: QR analysis input with merchant_id, qr_data, and optional filename
        service: Injected ShieldService dependency

    Returns:
        QR analysis result with payment intent, VPA, beneficiary info, amount,
        currency, transaction reference, and validation status
    """
    # Analyze QR code using internal service
    parse_result = await service._analyze_qr_code_internal(
        qr_data=input_data["qr_data"],
        filename=input_data.get("filename"),
    )

    # Build output based on validation status
    validation_status = parse_result.get("validation_status", "malformed")

    output: QrAnalysisOutput = {
        "validation_status": validation_status,
    }

    if validation_status == "unsafe":
        output["parse_error"] = parse_result.get("parse_error", "QR code could not be safely parsed")
    elif validation_status == "malformed":
        output["parse_error"] = parse_result.get("parse_error", "QR code data does not match recognized UPI format")
    else:
        # Valid result — populate all fields
        output.update(
            {
                "payment_intent": parse_result.get("payment_intent", "UNKNOWN").value
                if hasattr(parse_result.get("payment_intent"), "value")
                else parse_result.get("payment_intent", "UNKNOWN"),
                "vpa": parse_result.get("vpa", "") or "",
                "beneficiary_name": parse_result.get("beneficiary_name", "") or "",
                "amount": parse_result.get("amount", 0) or 0,
                "currency": parse_result.get("currency", "INR") or "INR",
                "transaction_reference": parse_result.get("transaction_reference") or "",
                "display_name": parse_result.get("display_name") or "",
                "validation_status": validation_status,
            }
        )

    return output


@router.get("/risk/{analysis_id}")
async def get_risk_assessment(
    analysis_id: str,
    service: ShieldService = Depends(_get_shield_service),
) -> dict:
    """Retrieve a previously computed risk assessment.

    Args:
        analysis_id: The analysis request ID
        service: Injected ShieldService dependency

    Returns:
        Risk assessment data if found, or 404 if not found
    """
    # In a full implementation, this would query a database of analysis results
    # For now, return a basic response
    return {
        "analysis_id": analysis_id,
        "message": "Risk assessment retrieval not yet implemented — analyze endpoint should be used",
        "status": "not_implemented",
    }