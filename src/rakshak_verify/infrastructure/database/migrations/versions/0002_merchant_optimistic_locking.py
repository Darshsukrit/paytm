"""Add version column to merchants table for optimistic locking.

REPO-001: MerchantRepository.update() now uses optimistic locking via a
version column. This migration adds the column so concurrent merchant
updates are detected and rejected with InvalidStateTransition.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_merchant_optimistic_locking"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "merchants",
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("merchants", "version")
