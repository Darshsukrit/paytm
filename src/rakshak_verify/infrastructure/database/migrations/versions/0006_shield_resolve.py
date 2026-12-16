"""Persist Shield analyses, Resolve cases, and workflow idempotency."""

import sqlalchemy as sa
from alembic import op

revision = "0006_shield_resolve"
down_revision = "0005_verify_workflow"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "shield_analyses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_shield_analyses_merchant_id", "shield_analyses", ["merchant_id"])
    op.create_table(
        "dispute_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("verification_id", sa.String(36), sa.ForeignKey("verification_requests.id")),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dispute_cases_merchant_id", "dispute_cases", ["merchant_id"])
    op.create_table(
        "workflow_operations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("merchant_id", sa.String(36), sa.ForeignKey("merchants.id"), nullable=False),
        sa.Column("scope", sa.String(96), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.UniqueConstraint("merchant_id", "scope", "key", name="uq_workflow_operation"),
    )
    op.create_index("ix_workflow_operations_merchant_id", "workflow_operations", ["merchant_id"])


def downgrade():
    op.drop_table("workflow_operations")
    op.drop_table("dispute_cases")
    op.drop_table("shield_analyses")
