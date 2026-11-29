"""Link receipts and payments to their reversal journals.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "receipts", sa.Column("reversal_journal_id", sa.String(36), nullable=True)
    )
    op.add_column(
        "payments", sa.Column("reversal_journal_id", sa.String(36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("payments", "reversal_journal_id")
    op.drop_column("receipts", "reversal_journal_id")