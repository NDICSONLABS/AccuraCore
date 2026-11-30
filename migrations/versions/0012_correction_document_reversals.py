"""Link credit notes and debit notes to their reversal journals.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "credit_notes", sa.Column("reversal_journal_id", sa.String(36), nullable=True)
    )
    op.add_column(
        "debit_notes", sa.Column("reversal_journal_id", sa.String(36), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("debit_notes", "reversal_journal_id")
    op.drop_column("credit_notes", "reversal_journal_id")