"""Repository interfaces (application layer abstractions).

Implemented by the infrastructure layer. The application layer depends on
these abstractions, not on SQLAlchemy or any concrete store.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Sequence

from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.entities.merchant import Merchant
from rakshak_verify.domain.entities.notification import Notification
from rakshak_verify.domain.entities.user import User
from rakshak_verify.domain.entities.verification_request import VerificationRequest
from rakshak_verify.domain.value_objects.idempotency_key import IdempotencyKey


class MerchantRepository(ABC):
    @abstractmethod
    async def get_by_id(self, merchant_id: str) -> Optional[Merchant]: ...

    @abstractmethod
    async def get_by_api_key_lookup(self, api_key_lookup: str) -> Optional[Merchant]: ...

    @abstractmethod
    async def create(self, merchant: Merchant) -> Merchant: ...

    @abstractmethod
    async def update(self, merchant: Merchant, expected_version: int) -> Merchant: ...


class VerificationRepository(ABC):
    @abstractmethod
    async def get_by_id(self, verification_id: str) -> Optional[VerificationRequest]: ...

    @abstractmethod
    async def get_by_order_id_and_merchant(
        self, order_id: str, merchant_id: str
    ) -> Optional[VerificationRequest]: ...

    @abstractmethod
    async def get_by_idempotency_key(
        self, idempotency_key: IdempotencyKey, merchant_id: str
    ) -> Optional[VerificationRequest]: ...

    @abstractmethod
    async def create(self, verification: VerificationRequest) -> VerificationRequest: ...

    @abstractmethod
    async def update(
        self, verification: VerificationRequest, expected_version: int
    ) -> VerificationRequest:
        """Optimistic locking update. Raises if version mismatch."""

    @abstractmethod
    async def list_by_merchant(
        self, merchant_id: str, limit: int = 100, offset: int = 0
    ) -> Sequence[VerificationRequest]: ...


class EvidenceRepository(ABC):
    @abstractmethod
    async def create(self, evidence: Evidence) -> Evidence: ...

    @abstractmethod
    async def get_by_verification_id(self, verification_id: str) -> Sequence[Evidence]: ...

    @abstractmethod
    async def get_latest_chain_hash(self, verification_id: str) -> Optional[str]:
        """Return the chain_hash of the most recent evidence link, or None."""


class AuditRepository(ABC):
    @abstractmethod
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
    ) -> None: ...


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: str) -> Optional[User]: ...

    @abstractmethod
    async def get_by_username(self, username: str) -> Optional[User]: ...

    @abstractmethod
    async def get_by_username_and_merchant(
        self, username: str, merchant_id: str
    ) -> Optional[User]: ...

    @abstractmethod
    async def create(self, user: User) -> User: ...

    @abstractmethod
    async def update(self, user: User) -> User: ...


class NotificationRepository(ABC):
    @abstractmethod
    async def create(self, notification: Notification) -> Notification: ...

    @abstractmethod
    async def get_by_id(self, notification_id: str) -> Optional[Notification]: ...

    @abstractmethod
    async def get_by_merchant(
        self, merchant_id: str, limit: int = 100, offset: int = 0
    ) -> Sequence[Notification]: ...

    @abstractmethod
    async def get_by_user(
        self, user_id: str, limit: int = 100, offset: int = 0
    ) -> Sequence[Notification]: ...

    @abstractmethod
    async def get_pending_delivery(self, limit: int = 100) -> Sequence[Notification]: ...

    @abstractmethod
    async def update(self, notification: Notification) -> Notification: ...

    @abstractmethod
    async def mark_delivered(self, notification_id: str) -> Optional[Notification]: ...

    @abstractmethod
    async def mark_failed(self, notification_id: str, reason: str) -> Optional[Notification]: ...
