"""Per-entity impairment apportionment mode for the Bilan.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-29
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entity_report_config",
        sa.Column(
            "impairment_apportionment",
            sa.String(24),
            nullable=False,
            server_default="CODE_CATEGORY",
        ),
    )


def downgrade() -> None:
    op.drop_column("entity_report_config", "impairment_apportionment")