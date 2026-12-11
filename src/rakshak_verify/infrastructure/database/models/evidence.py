"""Evidence SQLAlchemy model — immutable SHA256 hash-chain link.

Each evidence record is a link in the chain:
  chain_hash = SHA256(previous_chain_hash + request_hash + response_hash)
Genesis: previous_chain_hash = "genesis"
"""

from __future__ import annotations

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from rakshak_verify.infrastructure.database.models.base import Base


class EvidenceModel(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    verification_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("verification_requests.id"), nullable=False, index=True
    )
    previous_chain_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chain_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    raw_request: Mapped[str] = mapped_column(String, nullable=False)  # JSON text
    raw_response: Mapped[str] = mapped_column(String, nullable=False)  # JSON text
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("ix_evidence_verification_created", "verification_id", "created_at"),)
