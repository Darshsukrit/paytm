"""Merchant SQLAlchemy model — tenant-level identity with argon2id API key hash."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, List

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rakshak_verify.infrastructure.database.models.base import Base

if TYPE_CHECKING:
    from rakshak_verify.domain.entities.merchant import Merchant
    from rakshak_verify.infrastructure.database.models.notification import NotificationModel


class MerchantModel(Base):
    __tablename__ = "merchants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    api_key_lookup: Mapped[str] = mapped_column(String(64), nullable=False, index=True, unique=True)
    api_key_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    notifications: Mapped[List["NotificationModel"]] = relationship(
        "NotificationModel", back_populates="merchant", lazy="dynamic"
    )

    def to_entity(self) -> "Merchant":
        from rakshak_verify.domain.entities.merchant import Merchant

        return Merchant(
            id=self.id,
            api_key_lookup=self.api_key_lookup,
            api_key_hash=self.api_key_hash,
            name=self.name,
            is_active=self.is_active,
            created_at=self.created_at,
            version=self.version,
        )
