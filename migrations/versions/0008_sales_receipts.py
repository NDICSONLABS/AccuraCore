"""Credit notes, receipts, allocations; posting-config advances option.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-26
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entity_posting_config",
        sa.Column("advances_account_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "entity_posting_config",
        sa.Column(
            "unallocated_to_advances",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_table(
        "credit_notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("customer_id", sa.String(36), nullable=False),
        sa.Column("invoice_id", sa.String(36), nullable=True, index=True),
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
        "credit_note_lines",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("credit_note_id", sa.String(36),
                  sa.ForeignKey("credit_notes.id"), nullable=False, index=True),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
    )
    op.create_table(
        "receipts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("customer_id", sa.String(36), nullable=False),
        sa.Column("number", sa.String(64), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("creator_user_id", sa.String(36), nullable=False),
        sa.Column("cash_account_id", sa.String(36), nullable=False),
        sa.Column("advances_account_id", sa.String(36), nullable=True),
        sa.Column("journal_id", sa.String(36), nullable=True),
        sa.Column("engine_reference", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_id", "number"),
    )
    op.create_table(
        "receipt_allocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("receipt_id", sa.String(36),
                  sa.ForeignKey("receipts.id"), nullable=False, index=True),
        sa.Column("invoice_id", sa.String(36), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("receipt_allocations")
    op.drop_table("receipts")
    op.drop_table("credit_note_lines")
    op.drop_table("credit_notes")
    op.drop_column("entity_posting_config", "unallocated_to_advances")
    op.drop_column("entity_posting_config", "advances_account_id")