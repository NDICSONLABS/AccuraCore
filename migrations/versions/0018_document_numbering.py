"""Gapless per-entity document numbering, allocated at posting.

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-29
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_TABLES = (
    "invoices",
    "credit_notes",
    "receipts",
    "bills",
    "debit_notes",
    "payments",
)


def upgrade() -> None:
    op.create_table(
        "document_numbering",
        sa.Column("entity_id", sa.String(36), primary_key=True),
        sa.Column("document_type", sa.String(32), primary_key=True),
        sa.Column("prefix", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "document_sequences",
        sa.Column("entity_id", sa.String(36), primary_key=True),
        sa.Column("document_type", sa.String(32), primary_key=True),
        sa.Column("year", sa.Integer(), primary_key=True),
        sa.Column("next_value", sa.Integer(), nullable=False),
    )
    for table in _DOCUMENT_TABLES:
        op.add_column(table, sa.Column("official_number", sa.String(64), nullable=True))
        op.create_unique_constraint(
            f"uq_{table}_entity_official_number", table, ["entity_id", "official_number"]
        )


def downgrade() -> None:
    for table in reversed(_DOCUMENT_TABLES):
        op.drop_constraint(
            f"uq_{table}_entity_official_number", table, type_="unique"
        )
        op.drop_column(table, "official_number")
    op.drop_table("document_sequences")
    op.drop_table("document_numbering")