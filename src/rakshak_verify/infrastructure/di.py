"""Dependency injection container — wires infrastructure, application, and API layers.

Reads Settings, instantiates repositories, services, and the Paytm adapter
(mock or live based on paytm_adapter_mode). Provides FastAPI dependency
callables for route handlers.
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from typing import AsyncGenerator, Callable, Optional

from argon2 import PasswordHasher
from sqlalchemy.ext.asyncio import AsyncSession

# ConnectionManager and get_connection_manager imported lazily to avoid circular imports
from rakshak_verify.application.repositories import NotificationRepository
from rakshak_verify.application.services.evidence_service import EvidenceService
from rakshak_verify.application.services.notification_service import NotificationService
from rakshak_verify.application.services.verification_service import VerificationService
from rakshak_verify.application.use_cases.authenticate_user import AuthenticateUser
from rakshak_verify.application.use_cases.create_verification import CreateVerification
from rakshak_verify.application.use_cases.get_evidence import GetEvidence
from rakshak_verify.application.use_cases.get_verification import GetVerification
from rakshak_verify.application.use_cases.register_user import RegisterUser
from rakshak_verify.domain.services.paytm_adapter_protocol import PaytmAdapterProtocol
from rakshak_verify.infrastructure.adapters.paytm.mock_adapter import MockPaytmAdapter
from rakshak_verify.infrastructure.adapters.paytm.paytm_adapter import PaytmAdapter
from rakshak_verify.infrastructure.adapters.tts import (
    MockTTSAdapter,
    SarvamTTSAdapter,
    TTSAdapterProtocol,
)
from rakshak_verify.infrastructure.config.settings import Settings
from rakshak_verify.infrastructure.database.repositories.repository import (
    SqlAlchemyAuditRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMerchantRepository,
    SqlAlchemyNotificationRepository,
    SqlAlchemyUserRepository,
    SqlAlchemyVerificationRepository,
)
from rakshak_verify.infrastructure.database.session import close_db, get_session, init_db


class Container:
    """Holds all wired dependencies. Created once at app startup."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._session_factory: Optional[Callable[[], AbstractAsyncContextManager[AsyncSession]]] = (
            None
        )
        self._merchant_repo: Optional[SqlAlchemyMerchantRepository] = None
        self._verification_repo: Optional[SqlAlchemyVerificationRepository] = None
        self._evidence_repo: Optional[SqlAlchemyEvidenceRepository] = None
        self._audit_repo: Optional[SqlAlchemyAuditRepository] = None
        self._paytm_adapter: Optional[PaytmAdapterProtocol] = None
        self._verification_service: Optional[VerificationService] = None
        self._evidence_service: Optional[EvidenceService] = None
        self._tts_adapter: Optional[TTSAdapterProtocol] = None
        self._ph: Optional[PasswordHasher] = None

    async def initialize(self) -> None:
        """Initialize database and all services. Call at app startup."""
        init_db(self.settings)
        self._session_factory = get_session

        # Repositories are created per-request from the session
        self._paytm_adapter = self._build_paytm_adapter()
        self._tts_adapter = self._build_tts_adapter()
        self._ph = PasswordHasher(
            time_cost=self.settings.argon2_time_cost,
            memory_cost=self.settings.argon2_memory_cost,
            parallelism=self.settings.argon2_parallelism,
        )

    async def shutdown(self) -> None:
        """Close database engine. Call at app shutdown."""
        if isinstance(self._paytm_adapter, PaytmAdapter):
            await self._paytm_adapter.aclose()
        await close_db()

    def _build_paytm_adapter(self) -> PaytmAdapterProtocol:
        if self.settings.paytm_adapter_mode == "live":
            return PaytmAdapter(
                merchant_id=self.settings.paytm_merchant_id or "",
                tenant_id=self.settings.paytm_tenant_id,
                merchant_key=self.settings.paytm_merchant_key,
                base_url=self.settings.paytm_base_url,
                order_status_path=self.settings.paytm_order_status_path,
                failure_threshold=self.settings.circuit_breaker_failure_threshold,
                recovery_timeout=self.settings.circuit_breaker_recovery_timeout,
            )
        return MockPaytmAdapter()

    def _build_tts_adapter(self) -> TTSAdapterProtocol:
        """Build TTS adapter based on configuration."""
        if self.settings.sarvam_api_key:
            return SarvamTTSAdapter.from_settings(self.settings)
        return MockTTSAdapter()

    async def _get_session(self) -> AsyncGenerator[AsyncSession, None]:
        async with get_session() as session:
            yield session

    def merchant_repo(self, session: AsyncSession) -> SqlAlchemyMerchantRepository:
        return SqlAlchemyMerchantRepository(session)

    def verification_repo(self, session: AsyncSession) -> SqlAlchemyVerificationRepository:
        return SqlAlchemyVerificationRepository(session)

    def evidence_repo(self, session: AsyncSession) -> SqlAlchemyEvidenceRepository:
        return SqlAlchemyEvidenceRepository(session)

    def audit_repo(self, session: AsyncSession) -> SqlAlchemyAuditRepository:
        return SqlAlchemyAuditRepository(session)

    def notification_repo(self, session: AsyncSession) -> NotificationRepository:
        return SqlAlchemyNotificationRepository(session)

    def verification_service(
        self,
        session: AsyncSession,
    ) -> VerificationService:
        if self._paytm_adapter is None:
            raise RuntimeError("Paytm adapter not initialized")
        return VerificationService(
            merchant_repo=self.merchant_repo(session),
            verification_repo=self.verification_repo(session),
            evidence_repo=self.evidence_repo(session),
            audit_repo=self.audit_repo(session),
            paytm_adapter=self._paytm_adapter,
            is_simulated=self.settings.paytm_adapter_mode == "mock",
            notification_service=self.notification_service(session),
        )

    def evidence_service(
        self,
        session: AsyncSession,
    ) -> EvidenceService:
        return EvidenceService(
            evidence_repo=self.evidence_repo(session),
        )

    def notification_service(
        self,
        session: AsyncSession,
    ) -> NotificationService:
        # Lazy import to avoid circular dependency
        from rakshak_verify.api.routes.websocket import get_connection_manager

        return NotificationService(
            notification_repo=self.notification_repo(session),
            tts_adapter=self._tts_adapter,
            ws_connection_manager=get_connection_manager(),
        )

    def tts_adapter(self) -> TTSAdapterProtocol:
        if self._tts_adapter is None:
            raise RuntimeError("TTS adapter not initialized. Call Container.initialize() first.")
        return self._tts_adapter

    def create_verification_use_case(
        self,
        session: AsyncSession,
    ) -> CreateVerification:
        return CreateVerification(
            service=self.verification_service(session),
        )

    def get_verification_use_case(
        self,
        session: AsyncSession,
    ) -> GetVerification:
        return GetVerification(
            service=self.verification_service(session),
        )

    def get_evidence_use_case(
        self,
        session: AsyncSession,
    ) -> GetEvidence:
        return GetEvidence(
            service=self.evidence_service(session),
        )

    def user_repo(self, session: AsyncSession) -> SqlAlchemyUserRepository:
        return SqlAlchemyUserRepository(session)

    def register_user_use_case(
        self,
        session: AsyncSession,
    ) -> RegisterUser:
        if self._ph is None:
            raise RuntimeError("PasswordHasher not initialized. Call Container.initialize() first.")
        return RegisterUser(
            user_repo=self.user_repo(session),
            ph=self._ph,
        )

    def authenticate_user_use_case(
        self,
        session: AsyncSession,
    ) -> AuthenticateUser:
        if self._ph is None:
            raise RuntimeError("PasswordHasher not initialized. Call Container.initialize() first.")
        return AuthenticateUser(
            user_repo=self.user_repo(session),
            ph=self._ph,
        )


_container: Optional[Container] = None


def get_container() -> Container:
    """Return the global container. Must be initialized first."""
    if _container is None:
        raise RuntimeError("Container not initialized. Call create_container() first.")
    return _container


def create_container(settings: Settings) -> Container:
    """Create and initialize the global container."""
    global _container
    _container = Container(settings)
    return _container
