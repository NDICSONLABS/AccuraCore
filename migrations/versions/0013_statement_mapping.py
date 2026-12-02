"""Statement definitions and auditable account mapping.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "statement_definitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("kind", "version"),
    )
    op.create_table(
        "statement_lines",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("definition_id", sa.String(36),
                  sa.ForeignKey("statement_definitions.id"),
                  nullable=False, index=True),
        sa.Column("ref", sa.String(16), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("side", sa.String(16), nullable=True),
        sa.Column("negative", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("patterns", sa.JSON(), nullable=False),
        sa.Column("formula", sa.JSON(), nullable=True),
        sa.UniqueConstraint("definition_id", "ref"),
    )


def downgrade() -> None:
    op.drop_table("statement_lines")
    op.drop_table("statement_definitions")