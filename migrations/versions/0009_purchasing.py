"""Purchasing suppliers, bills, debit notes, posting config.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_id", "name"),
    )
    op.create_table(
        "purchasing_posting_config",
        sa.Column("entity_id", sa.String(36), primary_key=True),
        sa.Column("payable_account_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "bills",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("supplier_id", sa.String(36), nullable=False),
        sa.Column("number", sa.String(64), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("creator_user_id", sa.String(36), nullable=False),
        sa.Column("approved_by_user_id", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expense_account_id", sa.String(36), nullable=False),
        sa.Column("journal_id", sa.String(36), nullable=True),
        sa.Column("engine_reference", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_id", "number"),
    )
    op.create_table(
        "bill_lines",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("bill_id", sa.String(36),
                  sa.ForeignKey("bills.id"), nullable=False, index=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
    )
    op.create_table(
        "debit_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("supplier_id", sa.String(36), nullable=False),
        sa.Column("bill_id", sa.String(36), nullable=True, index=True),
        sa.Column("number", sa.String(64), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("creator_user_id", sa.String(36), nullable=False),
        sa.Column("approved_by_user_id", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returns_account_id", sa.String(36), nullable=False),
        sa.Column("journal_id", sa.String(36), nullable=True),
        sa.Column("engine_reference", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_id", "number"),
    )
    op.create_table(
        "debit_note_lines",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("debit_note_id", sa.String(36),
                  sa.ForeignKey("debit_notes.id"), nullable=False, index=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("debit_note_lines")
    op.drop_table("debit_notes")
    op.drop_table("bill_lines")
    op.drop_table("bills")
    op.drop_table("purchasing_posting_config")
    op.drop_table("suppliers")