"""SQLAlchemy repository implementations."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.application.repositories import (
    AuditRepository,
    EvidenceRepository,
    MerchantRepository,
    VerificationRepository,
)
from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey
from rakshak_verify.domain.value_objects.money import Money
from rakshak_verify.domain.value_objects.verification_state import VerificationState
from rakshak_verify.infrastructure.database.models.audit_log import AuditLogModel
from rakshak_verify.infrastructure.database.models.evidence import EvidenceModel
from rakshak_verify.infrastructure.database.models.merchant import MerchantModel
from rakshak_verify.infrastructure.database.models.verification_request import (
    VerificationRequestModel,
)


class SqlAlchemyMerchantRepository(MerchantRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, merchant_id: str) -> Optional[Merchant]:
        result = await self._session.execute(
            select(MerchantModel).where(MerchantModel.id == merchant_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_api_key_lookup(self, api_key_lookup: str) -> Optional[Merchant]:
        result = await self._session.execute(
            select(MerchantModel).where(MerchantModel.api_key_lookup == api_key_lookup)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def create(self, merchant: Merchant) -> Merchant:
        model = MerchantModel(
            id=merchant.id,
            api_key_hash=merchant.api_key_hash,
            name=merchant.name,
            is_active=merchant.is_active,
            created_at=merchant.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        return self._to_entity(model)

    async def update(self, merchant: Merchant, expected_version: int) -> Merchant:
        """Optimistic locking update: only succeeds if version matches."""
        result = await self._session.execute(
            update(MerchantModel)
            .where(MerchantModel.id == merchant.id)
            .where(MerchantModel.version == expected_version)
            .values(
                api_key_hash=merchant.api_key_hash,
                name=merchant.name,
                is_active=merchant.is_active,
                version=MerchantModel.version + 1,
            )
        )
        if result.rowcount == 0:  # type: ignore[attr-defined]
            from rakshak_verify.domain.exceptions import InvalidStateTransition

            current = await self.get_by_id(merchant.id)
            current_version = current.version if current else -1
            raise InvalidStateTransition(
                f"version {expected_version}",
                f"version {current_version} (concurrent modification)",
            )
        await self._session.flush()
        return merchant

    @staticmethod
    def _to_entity(model: MerchantModel) -> Merchant:
        return Merchant(
            id=model.id,
            api_key_lookup=model.api_key_lookup,
            api_key_hash=model.api_key_hash,
            name=model.name,
            is_active=model.is_active,
            created_at=model.created_at,
            version=model.version,
        )


class SqlAlchemyVerificationRepository(VerificationRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, verification_id: str) -> Optional[VerificationRequest]:
        result = await self._session.execute(
            select(VerificationRequestModel).where(VerificationRequestModel.id == verification_id)
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_order_id_and_merchant(
        self, order_id: str, merchant_id: str
    ) -> Optional[VerificationRequest]:
        result = await self._session.execute(
            select(VerificationRequestModel).where(
                VerificationRequestModel.order_id == order_id,
                VerificationRequestModel.merchant_id == merchant_id,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def get_by_idempotency_key(
        self, idempotency_key: IdempotencyKey, merchant_id: str
    ) -> Optional[VerificationRequest]:
        result = await self._session.execute(
            select(VerificationRequestModel).where(
                VerificationRequestModel.idempotency_key == str(idempotency_key),
                VerificationRequestModel.merchant_id == merchant_id,
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def create(self, verification: VerificationRequest) -> VerificationRequest:
        model = VerificationRequestModel(
            id=verification.id,
            merchant_id=verification.merchant_id,
            order_id=verification.order_id,
            amount_paise=verification.amount.paise,
            state=verification.state.value,
            idempotency_key=str(verification.idempotency_key)
            if verification.idempotency_key
            else None,
            created_at=verification.created_at,
            updated_at=verification.updated_at,
            version=verification.version,
            callback_url=verification.callback_url,
            provider_order_id=verification.provider_order_id,
            error_code=verification.error_code,
            error_message=verification.error_message,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as err:
            await self._session.rollback()
            from rakshak_verify.domain.exceptions import DuplicateRequest

            raise DuplicateRequest(
                f"Duplicate idempotency key for merchant {verification.merchant_id}"
            ) from err
        return self._to_entity(model)

    async def update(
        self, verification: VerificationRequest, expected_version: int
    ) -> VerificationRequest:
        """Optimistic locking update: only succeeds if version matches."""
        result = await self._session.execute(
            update(VerificationRequestModel)
            .where(
                VerificationRequestModel.id == verification.id,
                VerificationRequestModel.version == expected_version,
            )
            .values(
                state=verification.state.value,
                updated_at=verification.updated_at,
                version=verification.version,
                provider_order_id=verification.provider_order_id,
                error_code=verification.error_code,
                error_message=verification.error_message,
            )
        )
        if result.rowcount == 0:  # type: ignore[attr-defined]
            from rakshak_verify.domain.exceptions import InvalidStateTransition

            current = await self.get_by_id(verification.id)
            current_version = current.version if current else -1
            raise InvalidStateTransition(
                f"version {expected_version}",
                f"version {current_version} (concurrent modification)",
            )
        await self._session.flush()
        return verification

    async def list_by_merchant(
        self, merchant_id: str, limit: int = 100, offset: int = 0
    ) -> Sequence[VerificationRequest]:
        result = await self._session.execute(
            select(VerificationRequestModel)
            .where(VerificationRequestModel.merchant_id == merchant_id)
            .order_by(VerificationRequestModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._to_entity(m) for m in result.scalars().all()]

    @staticmethod
    def _to_entity(model: VerificationRequestModel) -> VerificationRequest:
        from datetime import datetime

        return VerificationRequest(
            id=model.id,
            merchant_id=model.merchant_id,
            order_id=model.order_id,
            amount=Money(paise=model.amount_paise),
            state=VerificationState(model.state),
            idempotency_key=IdempotencyKey(model.idempotency_key)
            if model.idempotency_key
            else None,  # type: ignore[arg-type]
            created_at=model.created_at
            if isinstance(model.created_at, datetime)
            else datetime.fromisoformat(str(model.created_at)),
            updated_at=model.updated_at
            if isinstance(model.updated_at, datetime)
            else datetime.fromisoformat(str(model.updated_at)),
            version=model.version,
            callback_url=model.callback_url,
            provider_order_id=model.provider_order_id,
            error_code=model.error_code,
            error_message=model.error_message,
        )


class SqlAlchemyEvidenceRepository(EvidenceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, evidence: Evidence) -> Evidence:
        model = EvidenceModel(
            id=evidence.id,
            verification_id=evidence.verification_id,
            previous_chain_hash=evidence.previous_chain_hash,
            request_hash=evidence.request_hash,
            response_hash=evidence.response_hash,
            chain_hash=evidence.chain_hash,
            raw_request=evidence.raw_request,
            raw_response=evidence.raw_response,
            created_at=evidence.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        return self._to_entity(model)

    async def get_by_verification_id(self, verification_id: str) -> Sequence[Evidence]:
        result = await self._session.execute(
            select(EvidenceModel)
            .where(EvidenceModel.verification_id == verification_id)
            .order_by(EvidenceModel.created_at.asc())
        )
        return [self._to_entity(m) for m in result.scalars().all()]

    async def get_latest_chain_hash(self, verification_id: str) -> Optional[str]:
        result = await self._session.execute(
            select(EvidenceModel.chain_hash)
            .where(EvidenceModel.verification_id == verification_id)
            .order_by(EvidenceModel.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _to_entity(model: EvidenceModel) -> Evidence:
        from datetime import datetime

        return Evidence(
            id=model.id,
            verification_id=model.verification_id,
            previous_chain_hash=model.previous_chain_hash,
            request_hash=model.request_hash,
            response_hash=model.response_hash,
            chain_hash=model.chain_hash,
            raw_request=model.raw_request,
            raw_response=model.raw_response,
            created_at=model.created_at
            if isinstance(model.created_at, datetime)
            else datetime.fromisoformat(str(model.created_at)),
        )


class SqlAlchemyAuditRepository(AuditRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        merchant_id: str,
        action: str,
        entity_type: str,
        entity_id: str,
        old_state: Optional[str] = None,
        new_state: Optional[str] = None,
        actor: Optional[str] = None,
        details: Optional[str] = None,
    ) -> None:
        model = AuditLogModel(
            id=str(uuid4()),
            merchant_id=merchant_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_state=old_state,
            new_state=new_state,
            actor=actor,
            details=details,
            created_at=datetime.now(timezone.utc),
        )
        self._session.add(model)
        await self._session.flush()
