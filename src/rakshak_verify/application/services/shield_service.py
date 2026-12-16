"""Persist deterministic advisory analysis of user-supplied payment context."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.schemas.protection import ShieldInput, ShieldList, ShieldOutput
from rakshak_verify.application.services.protection_errors import WorkflowError, require_mode
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.services.qr_analyzer import analyze_qr_code
from rakshak_verify.domain.services.risk_evaluator import RiskEvaluator
from rakshak_verify.domain.services.suspicious_message_analyzer import analyze_suspicious_message
from rakshak_verify.domain.value_objects.risk_signal import RiskLevel
from rakshak_verify.infrastructure.database.models.protection import ShieldAnalysisModel
from rakshak_verify.infrastructure.database.models.verification_request import (
    VerificationRequestModel,
)
from rakshak_verify.infrastructure.database.repositories.protection import ProtectionRepository


class ShieldService:
    def __init__(self, session: AsyncSession, environment: str):
        self.session = session
        self.environment = environment
        self.repo = ProtectionRepository(session)

    async def analyze(self, user: User, body: ShieldInput, key: str) -> ShieldOutput:
        require_mode(body.data_mode, self.environment)
        await self.repo.lock(user.merchant_id)
        fingerprint = self.repo.fingerprint(body.model_dump())
        previous = await self.repo.replay(user.merchant_id, "shield", key, fingerprint)
        if previous:
            return ShieldOutput.model_validate(previous)
        details = {}
        indicators = []
        version = "shield-context-v1"
        risk = "INSUFFICIENT_INFORMATION"
        explanation = "Available context does not establish beneficiary authenticity."
        if body.input_type == "sms":
            signals = analyze_suspicious_message(
                body.text, model_name="deterministic_rules", consent_present=True
            )
            level, explanation, rule = RiskEvaluator().evaluate(signals)
            risk, version = level.value, rule.value
            indicators = [
                {"indicator": s.indicator.value, "source": s.source, "provenance": s.provenance}
                for s in signals.get_valid()
            ]
        elif body.input_type == "qr_context":
            details = dict(analyze_qr_code(body.text))
            if details["validation_status"] != "valid":
                risk = "HIGH"
                explanation = (
                    "The submitted QR payload is malformed or uses an unsupported destination."
                )
                indicators = [{"indicator": "invalid_qr", "source": "qr_parser"}]
            else:
                explanation = (
                    "Payment fields parsed. Independently confirm the displayed payee and amount."
                )
        elif body.input_type == "amount":
            if body.amount_paise is None:
                raise WorkflowError(422, "An amount is required")
            if body.data_mode == "mock":
                amounts = [10000, 15000, 20000, 25000, 30000]
                source = "mock_fixture"
            else:
                amounts = list(
                    await self.session.scalars(
                        select(VerificationRequestModel.amount_paise)
                        .where(
                            VerificationRequestModel.merchant_id == user.merchant_id,
                            VerificationRequestModel.state == "VERIFIED",
                            VerificationRequestModel.is_simulated.is_(False),
                        )
                        .order_by(VerificationRequestModel.created_at.desc())
                        .limit(100)
                    )
                )
                source = "latest_verified_payments"
            details = {
                "amount_paise": body.amount_paise,
                "sample_count": len(amounts),
                "baseline_source": source,
            }
            if len(amounts) < 5:
                explanation = "At least five verified payments are needed for an amount comparison."
            else:
                minimum, maximum = min(amounts), max(amounts)
                outside = body.amount_paise < minimum or body.amount_paise > maximum
                details.update({"minimum_paise": minimum, "maximum_paise": maximum})
                risk = "MEDIUM" if outside else "LOW"
                explanation = (
                    "Amount falls outside the observed payment range."
                    if outside
                    else "Amount falls within the observed payment range."
                )
                indicators = [
                    {
                        "indicator": "outside_observed_range"
                        if outside
                        else "within_observed_range",
                        "source": source,
                    }
                ]
        else:
            records = await self.session.scalars(
                select(ShieldAnalysisModel)
                .where(ShieldAnalysisModel.merchant_id == user.merchant_id)
                .order_by(ShieldAnalysisModel.created_at.desc())
                .limit(100)
            )
            seen = sum(
                1
                for r in records
                if r.result["input_type"] == "beneficiary"
                and r.result["input_text"].casefold() == body.text.casefold()
                and r.result["is_simulated"] == (body.data_mode == "mock")
            )
            details = {"previous_analysis_count": seen, "source": "saved_beneficiary_analyses"}
            explanation = (
                f"This beneficiary text appears in {seen} earlier analyses. "
                "Confirm the payee independently."
            )
        result = ShieldOutput(
            analysis_id=str(uuid4()),
            input_type=body.input_type,
            input_text=body.text,
            risk_level=RiskLevel(risk),
            explanation=explanation,
            indicators=indicators,
            details=details,
            rule_version=version,
            is_simulated=body.data_mode == "mock",
            created_at=datetime.now(timezone.utc),
        )
        snapshot = result.model_dump(mode="json")
        self.session.add(
            ShieldAnalysisModel(
                id=result.analysis_id,
                merchant_id=user.merchant_id,
                result=snapshot,
                created_at=result.created_at,
            )
        )
        await self.repo.audit(
            user.merchant_id,
            "shield_analysis",
            result.analysis_id,
            user.id,
            "shield_analyzed",
            f"input_type={body.input_type}, rule={version}",
        )
        await self.repo.remember(user.merchant_id, "shield", key, fingerprint, snapshot)
        return result

    async def get(self, merchant_id: str, analysis_id: str) -> ShieldOutput:
        row = await self.session.scalar(
            select(ShieldAnalysisModel).where(
                ShieldAnalysisModel.id == analysis_id,
                ShieldAnalysisModel.merchant_id == merchant_id,
            )
        )
        if row is None:
            raise WorkflowError(404, "Analysis not found")
        return ShieldOutput.model_validate(row.result)

    async def list(self, merchant_id: str, limit: int, offset: int) -> ShieldList:
        rows = await self.session.scalars(
            select(ShieldAnalysisModel)
            .where(ShieldAnalysisModel.merchant_id == merchant_id)
            .order_by(ShieldAnalysisModel.created_at.desc(), ShieldAnalysisModel.id)
            .limit(limit)
            .offset(offset)
        )
        return ShieldList(
            items=[ShieldOutput.model_validate(r.result) for r in rows], limit=limit, offset=offset
        )
