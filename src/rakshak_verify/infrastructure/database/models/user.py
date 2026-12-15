"""User SQLAlchemy model — merchant tenant user with argon2id password hash."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, List

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rakshak_verify.infrastructure.database.models.base import Base

if TYPE_CHECKING:
    from rakshak_verify.domain.entities.user import User
    from rakshak_verify.infrastructure.database.models.notification import NotificationModel


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(255), nullable=False, index=True, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    merchant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    notifications: Mapped[List["NotificationModel"]] = relationship(
        "NotificationModel", back_populates="user", lazy="dynamic"
    )

    def to_entity(self) -> "User":
        from rakshak_verify.domain.entities.user import User
        from rakshak_verify.domain.value_objects.role import Role

        return User(
            id=self.id,
            username=self.username,
            password_hash=self.password_hash,
            role=Role(self.role),
            merchant_id=self.merchant_id,
            is_active=self.is_active,
            created_at=self.created_at,
            version=self.version,
        )
