"""Persistent grievance intake, classification, review, and audit history."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.schemas.protection import (
    CaseAction,
    ComplaintInput,
    DisputeList,
    DisputeOutput,
    PolicyOutput,
)
from rakshak_verify.application.services.protection_errors import WorkflowError, require_mode
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.services.complaint_classifier import classify_complaint
from rakshak_verify.domain.value_objects.dispute_state import (
    DISPUTE_ACTION_TRANSITIONS as TRANSITIONS,
)
from rakshak_verify.domain.value_objects.role import Role
from rakshak_verify.infrastructure.database.models.protection import DisputeCaseModel
from rakshak_verify.infrastructure.database.models.verification_request import (
    VerificationRequestModel,
)
from rakshak_verify.infrastructure.database.repositories.protection import ProtectionRepository

REVIEWERS = {Role.ADMINISTRATOR, Role.MERCHANT_OWNER, Role.SUPPORT_AGENT, Role.RISK_ANALYST}


class ResolveService:
    def __init__(self, session: AsyncSession, environment: str):
        self.session = session
        self.environment = environment
        self.repo = ProtectionRepository(session)

    async def owned(self, merchant_id: str, case_id: str) -> DisputeCaseModel:
        row = await self.session.scalar(
            select(DisputeCaseModel)
            .where(DisputeCaseModel.merchant_id == merchant_id, DisputeCaseModel.id == case_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise WorkflowError(404, "Grievance not found")
        return row

    @staticmethod
    def actions(row: DisputeCaseModel, user: User) -> list[str]:
        actions = list(TRANSITIONS.get(row.state, {}))
        if row.data.get("proposal"):
            actions = [a for a in actions if a != "resolve"]
        else:
            actions = [a for a in actions if a not in {"approve", "reject"}]
        if user.role not in REVIEWERS:
            return [a for a in actions if a in {"escalate", "add_information"}]
        if row.data.get("proposed_by") == user.id:
            actions = [a for a in actions if a not in {"approve", "reject"}]
        return actions

    async def output(self, row: DisputeCaseModel, user: User) -> DisputeOutput:
        verification = None
        if row.verification_id:
            verification = await self.session.scalar(
                select(VerificationRequestModel).where(
                    VerificationRequestModel.id == row.verification_id,
                    VerificationRequestModel.merchant_id == user.merchant_id,
                )
            )
        policy = PolicyOutput(
            explanation="A reviewer must evaluate the complaint and supporting evidence. "
            "Refund eligibility and regulatory deadlines require confirmed transaction "
            "type and applicable policy.",
            verification_id=row.verification_id,
            verification_state=verification.state if verification else None,
            amount_paise=verification.amount_paise if verification else None,
        )
        return DisputeOutput(
            case_id=row.id,
            **row.data,
            verification_id=row.verification_id,
            verification_state=policy.verification_state,
            state=row.state,
            is_simulated=row.is_simulated,
            version=row.version,
            available_actions=self.actions(row, user),
            policy=policy,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def create(self, user: User, body: ComplaintInput, key: str) -> DisputeOutput:
        require_mode(body.data_mode, self.environment)
        await self.repo.lock(user.merchant_id)
        fingerprint = self.repo.fingerprint({**body.model_dump(), "actor": user.id})
        previous = await self.repo.replay(user.merchant_id, "resolve_create", key, fingerprint)
        if previous:
            return DisputeOutput.model_validate(previous)
        verification = None
        if body.transaction_reference:
            rows = list(
                await self.session.scalars(
                    select(VerificationRequestModel)
                    .where(
                        VerificationRequestModel.merchant_id == user.merchant_id,
                        or_(
                            VerificationRequestModel.id == body.transaction_reference,
                            VerificationRequestModel.order_id == body.transaction_reference,
                            VerificationRequestModel.provider_order_id
                            == body.transaction_reference,
                        ),
                    )
                    .limit(2)
                )
            )
            if not rows:
                raise WorkflowError(404, "Verification reference not found for this merchant")
            if len(rows) > 1:
                raise WorkflowError(
                    409, "Reference matches multiple records. Use the verification ID."
                )
            verification = rows[0]
            if verification.is_simulated and body.data_mode != "mock":
                raise WorkflowError(409, "Select mock mode to link a simulated verification")
            if not verification.is_simulated and body.data_mode == "mock":
                raise WorkflowError(409, "Mock grievances cannot link actual payment records")
        now = datetime.now(timezone.utc)
        category = classify_complaint(body.complaint_text).value
        row = DisputeCaseModel(
            id=str(uuid4()),
            merchant_id=user.merchant_id,
            verification_id=verification.id if verification else None,
            state="AWAITING_APPROVAL",
            version=0,
            is_simulated=body.data_mode == "mock",
            data={
                "complaint_text": body.complaint_text,
                "customer_reference": body.customer_reference,
                "category": category,
                "created_by": user.id,
                "proposal": None,
                "proposed_by": None,
                "resolution": None,
            },
            created_at=now,
            updated_at=now,
        )
        self.session.add(row)
        await self.repo.audit(
            user.merchant_id,
            "dispute_case",
            row.id,
            user.id,
            "complaint_received",
            "Complaint submitted with consent",
            new_state="RECEIVED",
        )
        await self.repo.audit(
            user.merchant_id,
            "dispute_case",
            row.id,
            user.id,
            "complaint_classified",
            category,
            old_state="RECEIVED",
            new_state="CLASSIFIED",
        )
        await self.repo.audit(
            user.merchant_id,
            "dispute_case",
            row.id,
            user.id,
            "review_requested",
            "Linked verification" if verification else "No verification reference supplied",
            old_state="CLASSIFIED",
            new_state=row.state,
        )
        result = await self.output(row, user)
        await self.repo.remember(
            user.merchant_id, "resolve_create", key, fingerprint, result.model_dump(mode="json")
        )
        return result

    async def act(self, user: User, case_id: str, body: CaseAction, key: str) -> DisputeOutput:
        await self.repo.lock(user.merchant_id)
        row = await self.owned(user.merchant_id, case_id)
        require_mode("mock" if row.is_simulated else "actual", self.environment)
        fingerprint = self.repo.fingerprint({**body.model_dump(), "actor": user.id})
        scope = "resolve_action:" + case_id
        previous = await self.repo.replay(user.merchant_id, scope, key, fingerprint)
        if previous:
            return DisputeOutput.model_validate(previous)
        if body.action not in {"escalate", "add_information"} and user.role not in REVIEWERS:
            raise WorkflowError(403, "A case reviewer is required for this action")
        if body.action in {"approve", "reject"} and row.data.get("proposed_by") == user.id:
            raise WorkflowError(403, "A different reviewer must decide on this proposal")
        if row.version != body.expected_version:
            raise WorkflowError(409, "Case changed. Refresh before taking action.")
        if body.action not in self.actions(row, user):
            raise WorkflowError(409, "Action is not allowed in the current case state")
        old_state = row.state
        row.state = TRANSITIONS[old_state][body.action]
        data = dict(row.data)
        if body.action == "propose":
            data.update(proposal=body.reason, proposed_by=user.id)
        elif body.action == "approve":
            data["resolution"] = data["proposal"]
        elif body.action == "resolve":
            if data.get("proposal"):
                raise WorkflowError(409, "The pending proposal requires a reviewer decision")
            data["resolution"] = body.reason
        elif body.action == "reject":
            data.update(proposal=None, proposed_by=None)
        row.data = data
        row.version += 1
        row.updated_at = datetime.now(timezone.utc)
        await self.repo.audit(
            user.merchant_id,
            "dispute_case",
            row.id,
            user.id,
            "grievance_" + body.action,
            body.reason,
            old_state=old_state,
            new_state=row.state,
        )
        result = await self.output(row, user)
        await self.repo.remember(
            user.merchant_id, scope, key, fingerprint, result.model_dump(mode="json")
        )
        return result

    async def get(self, user: User, case_id: str) -> DisputeOutput:
        return await self.output(await self.owned(user.merchant_id, case_id), user)

    async def list(self, user: User, limit: int, offset: int) -> DisputeList:
        rows = await self.session.scalars(
            select(DisputeCaseModel)
            .where(DisputeCaseModel.merchant_id == user.merchant_id)
            .order_by(DisputeCaseModel.created_at.desc(), DisputeCaseModel.id)
            .limit(limit)
            .offset(offset)
        )
        return DisputeList(
            items=[await self.output(r, user) for r in rows], limit=limit, offset=offset
        )
