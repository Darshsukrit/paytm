"""Private uploaded evidence and persisted extraction attempts."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from rakshak_verify.infrastructure.database.models.base import Base


class CaseEvidenceModel(Base):
    __tablename__ = "case_evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    storage_id: Mapped[str] = mapped_column(String(64), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    content_type: Mapped[str] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("uq_case_evidence_hash", "case_id", "sha256", unique=True),)


class ExtractionModel(Base):
    __tablename__ = "extraction_attempts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("case_evidence.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    extraction_status: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str | None] = mapped_column(String(128))
    evidence_sha256: Mapped[str] = mapped_column(String(64))
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    schema_valid: Mapped[bool] = mapped_column(Boolean)
    failure_category: Mapped[str] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict[str, Any]] = mapped_column(JSON)
    __table_args__ = (Index("uq_extraction_case_key", "case_id", "idempotency_key", unique=True),)


class WebhookReceiptModel(Base):
    __tablename__ = "webhook_receipts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
