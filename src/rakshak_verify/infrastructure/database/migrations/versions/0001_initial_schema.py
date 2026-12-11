"""Initial schema for Paytm Rakshak Verify.

Creates the merchants, verification_requests, evidence, and audit_logs
tables that back the financial trust backend.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "merchants",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("api_key_lookup", sa.String(64), nullable=False),
        sa.Column("api_key_hash", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_merchants"),
    )
    op.create_index("ix_merchants_api_key_lookup", "merchants", ["api_key_lookup"], unique=True)

    op.create_table(
        "verification_requests",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("merchant_id", sa.String(36), nullable=False, index=True),
        sa.Column("order_id", sa.String(255), nullable=False, index=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(32), nullable=False, index=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("callback_url", sa.String(500), nullable=True),
        sa.Column("provider_order_id", sa.String(255), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_verification_requests_merchant_id_merchants"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verification_requests"),
        sa.UniqueConstraint("idempotency_key", name="uq_verification_requests_idempotency_key"),
    )
    op.create_index(
        "ix_verification_requests_merchant_order",
        "verification_requests",
        ["merchant_id", "order_id"],
    )
    op.create_index(
        "ix_verification_requests_idempotency",
        "verification_requests",
        ["idempotency_key"],
    )

    op.create_table(
        "evidence",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column(
            "verification_id",
            sa.String(36),
            nullable=False,
            index=True,
        ),
        sa.Column("previous_chain_hash", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_hash", sa.String(64), nullable=False),
        sa.Column("chain_hash", sa.String(64), nullable=False, index=True),
        sa.Column("raw_request", sa.String(), nullable=False),
        sa.Column("raw_response", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["verification_id"],
            ["verification_requests.id"],
            name="fk_evidence_verification_id_verification_requests",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_evidence"),
    )
    op.create_index(
        "ix_evidence_verification_created",
        "evidence",
        ["verification_id", "created_at"],
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("merchant_id", sa.String(36), nullable=False, index=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("old_state", sa.String(32), nullable=True),
        sa.Column("new_state", sa.String(32), nullable=True),
        sa.Column("actor", sa.String(255), nullable=True),
        sa.Column("details", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index(
        "ix_audit_logs_merchant_created",
        "audit_logs",
        ["merchant_id", "created_at"],
    )
    op.create_index(
        "ix_audit_logs_entity",
        "audit_logs",
        ["entity_type", "entity_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_merchant_created", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_evidence_verification_created", table_name="evidence")
    op.drop_table("evidence")

    op.drop_index("ix_verification_requests_idempotency", table_name="verification_requests")
    op.drop_index("ix_verification_requests_merchant_order", table_name="verification_requests")
    op.drop_table("verification_requests")

    op.drop_index("ix_merchants_api_key_lookup", table_name="merchants")
    op.drop_table("merchants")
