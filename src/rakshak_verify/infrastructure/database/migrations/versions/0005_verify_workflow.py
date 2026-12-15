"""Complete Verify persistence, merchant idempotency, and webhook receipts.

Revision ID: 0005_verify_workflow
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_verify_workflow"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "verification_requests",
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "verification_requests", sa.Column("idempotency_payload_fingerprint", sa.String(64))
    )
    op.add_column("verification_requests", sa.Column("last_transition_reason", sa.String(64)))
    op.drop_constraint(
        "uq_verification_requests_idempotency_key", "verification_requests", type_="unique"
    )
    op.create_index(
        "ix_verification_requests_merchant_key",
        "verification_requests",
        ["merchant_id", "idempotency_key"],
        unique=True,
    )
    for name, size in [("storage_id", 64), ("storage_type", 16), ("storage_url", 500)]:
        op.add_column("evidence", sa.Column(name, sa.String(size)))
    op.create_table(
        "case_evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("verification_requests.id"), nullable=False
        ),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("storage_id", sa.String(64), nullable=False, unique=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("byte_size > 0 AND byte_size <= 10485760", name="ck_evidence_size"),
    )
    op.create_index("ix_case_evidence_case_id", "case_evidence", ["case_id"])
    op.create_index("ix_case_evidence_merchant_id", "case_evidence", ["merchant_id"])
    op.create_index("uq_case_evidence_hash", "case_evidence", ["case_id", "sha256"], unique=True)
    op.create_table(
        "extraction_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("verification_requests.id"), nullable=False
        ),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("evidence_id", sa.String(36), sa.ForeignKey("case_evidence.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("extraction_status", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(128)),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_valid", sa.Boolean(), nullable=False),
        sa.Column("failure_category", sa.String(64), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
    )
    for field in ["case_id", "merchant_id", "evidence_id"]:
        op.create_index("ix_extraction_attempts_" + field, "extraction_attempts", [field])
    op.create_index(
        "uq_extraction_case_key", "extraction_attempts", ["case_id", "idempotency_key"], unique=True
    )
    op.create_table(
        "webhook_receipts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("verification_requests.id"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_webhook_receipts_merchant_id", "webhook_receipts", ["merchant_id"])


def downgrade() -> None:
    op.drop_column("verification_requests", "is_simulated")
    op.drop_table("webhook_receipts")
    op.drop_table("extraction_attempts")
    op.drop_table("case_evidence")
    for name in ["storage_id", "storage_type", "storage_url"]:
        op.drop_column("evidence", name)
    op.drop_index("ix_verification_requests_merchant_key", table_name="verification_requests")
    # Refuse rollback if keys have since been reused legitimately across merchants.
    op.create_unique_constraint(
        "uq_verification_requests_idempotency_key", "verification_requests", ["idempotency_key"]
    )
    op.drop_column("verification_requests", "last_transition_reason")
    op.drop_column("verification_requests", "idempotency_payload_fingerprint")
