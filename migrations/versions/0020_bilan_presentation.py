"""Per-entity Bilan presentation mode: standard or comparative.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-13
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entity_report_config",
        sa.Column(
            "bilan_presentation",
            sa.String(24),
            nullable=False,
            server_default="STANDARD",
        ),
    )


def downgrade() -> None:
    op.drop_column("entity_report_config", "bilan_presentation")