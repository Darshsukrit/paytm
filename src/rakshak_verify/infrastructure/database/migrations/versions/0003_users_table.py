"""Add users table for merchant tenant identity and authentication.

Creates the users table backing RBAC auth. Each user belongs to a single
merchant tenant and signs in with username + argon2id password.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_users_table"
down_revision = "0002_merchant_optimistic_locking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("username", sa.String(255), nullable=False, index=True, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(64), nullable=False),
        sa.Column("merchant_id", sa.String(36), nullable=False, index=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_users_merchant_id_merchants"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("ix_users_merchant_id", "users", ["merchant_id"])


def downgrade() -> None:
    op.drop_index("ix_users_merchant_id", table_name="users")
    op.drop_table("users")
