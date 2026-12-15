"""VerificationRequest SQLAlchemy model — 7-state verification state machine.

Optimistic locking via version column. Merchant_id provides tenant isolation.
Amount stored as integer paise.

Idempotency is merchant-scoped: (merchant_id, idempotency_key) must be unique.
Payload fingerprint enables "different payload, same key" detection.
"""

from __future__ import annotations

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rakshak_verify.infrastructure.database.models.base import Base


class VerificationRequestModel(Base):
    __tablename__ = "verification_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    merchant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("merchants.id"), nullable=False, index=True
    )
    order_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_payload_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    callback_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provider_order_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_transition_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        Index(
            "ix_verification_requests_merchant_order",
            "merchant_id",
            "order_id",
        ),
        Index(
            "ix_verification_requests_merchant_key",
            "merchant_id",
            "idempotency_key",
            unique=True,
        ),
    )

    merchant = relationship("MerchantModel", backref="verification_requests")
