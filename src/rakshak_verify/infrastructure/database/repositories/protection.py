"""Transactional persistence shared by the Shield and Resolve workflows."""

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.api.schemas.protection import HistoryItem, HistoryOutput
from rakshak_verify.domain.exceptions import DuplicateRequest
from rakshak_verify.infrastructure.database.models.audit_log import AuditLogModel
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.protection import WorkflowOperationModel


class ProtectionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def lock(self, merchant_id: str) -> None:
        await self.session.execute(
            select(MerchantModel.id).where(MerchantModel.id == merchant_id).with_for_update()
        )

    @staticmethod
    def fingerprint(payload: dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    async def replay(
        self, merchant_id: str, scope: str, key: str, fingerprint: str
    ) -> dict[str, Any] | None:
        record = await self.session.scalar(
            select(WorkflowOperationModel).where(
                WorkflowOperationModel.merchant_id == merchant_id,
                WorkflowOperationModel.scope == scope,
                WorkflowOperationModel.key == key,
            )
        )
        if record:
            if record.fingerprint != fingerprint:
                raise DuplicateRequest("Idempotency key conflict")
            return record.result
        return None

    async def remember(
        self, merchant_id: str, scope: str, key: str, fingerprint: str, result: dict[str, Any]
    ) -> None:
        self.session.add(
            WorkflowOperationModel(
                id=str(uuid4()),
                merchant_id=merchant_id,
                scope=scope,
                key=key,
                fingerprint=fingerprint,
                result=result,
            )
        )
        await self.session.flush()

    async def audit(
        self,
        merchant_id: str,
        entity_type: str,
        entity_id: str,
        actor: str,
        action: str,
        reason: str,
        old_state: str | None = None,
        new_state: str | None = None,
    ) -> None:
        self.session.add(
            AuditLogModel(
                id=str(uuid4()),
                merchant_id=merchant_id,
                entity_type=entity_type,
                entity_id=entity_id,
                actor=actor,
                action=action,
                details=reason,
                old_state=old_state,
                new_state=new_state,
                created_at=datetime.now(timezone.utc),
            )
        )

    async def history(
        self, merchant_id: str, entity_type: str, entity_id: str, limit: int, offset: int
    ) -> HistoryOutput:
        records = await self.session.scalars(
            select(AuditLogModel)
            .where(
                AuditLogModel.merchant_id == merchant_id,
                AuditLogModel.entity_type == entity_type,
                AuditLogModel.entity_id == entity_id,
            )
            .order_by(AuditLogModel.created_at, AuditLogModel.id)
            .limit(limit)
            .offset(offset)
        )
        return HistoryOutput(
            items=[HistoryItem.model_validate(r, from_attributes=True) for r in records],
            limit=limit,
            offset=offset,
        )
