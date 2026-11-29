"""Supplier payments, allocations, prepayments and approval config.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "purchasing_posting_config",
        sa.Column("prepayments_account_id", sa.String(36), nullable=True),
    )
    op.add_column(
        "purchasing_posting_config",
        sa.Column(
            "unallocated_to_prepayments",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "purchasing_posting_config",
        sa.Column(
            "payment_approval_required",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("entity_id", sa.String(36), nullable=False, index=True),
        sa.Column("supplier_id", sa.String(36), nullable=False),
        sa.Column("number", sa.String(64), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("creator_user_id", sa.String(36), nullable=False),
        sa.Column("approved_by_user_id", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cash_account_id", sa.String(36), nullable=False),
        sa.Column("prepayments_account_id", sa.String(36), nullable=True),
        sa.Column("journal_id", sa.String(36), nullable=True),
        sa.Column("engine_reference", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_id", "number"),
    )
    op.create_table(
        "payment_allocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_id", sa.String(36),
                  sa.ForeignKey("payments.id"), nullable=False, index=True),
        sa.Column("bill_id", sa.String(36), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(13, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("payment_allocations")
    op.drop_table("payments")
    op.drop_column("purchasing_posting_config", "payment_approval_required")
    op.drop_column("purchasing_posting_config", "unallocated_to_prepayments")
    op.drop_column("purchasing_posting_config", "prepayments_account_id")