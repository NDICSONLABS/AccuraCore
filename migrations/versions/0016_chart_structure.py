"""Chart of accounts: bilingual labels, hierarchy, classification, postability.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-29
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("label_en", sa.String(500), nullable=True))
    op.add_column("accounts", sa.Column("parent_code", sa.String(8), nullable=True))
    op.add_column("accounts", sa.Column("class_number", sa.Integer(), nullable=True))
    op.add_column("accounts", sa.Column("level", sa.Integer(), nullable=True))
    op.add_column("accounts", sa.Column("nature", sa.String(32), nullable=True))
    op.add_column(
        "accounts",
        sa.Column("postable", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "accounts",
        sa.Column("is_official", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_unique_constraint(
        "uq_accounts_entity_code_chart", "accounts", ["entity_id", "code"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_accounts_entity_code_chart", "accounts", type_="unique")
    op.drop_column("accounts", "is_official")
    op.drop_column("accounts", "postable")
    op.drop_column("accounts", "nature")
    op.drop_column("accounts", "level")
    op.drop_column("accounts", "class_number")
    op.drop_column("accounts", "parent_code")
    op.drop_column("accounts", "label_en")