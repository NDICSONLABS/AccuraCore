"""Cash-flow method and counterpart classification configuration.

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-28
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entity_report_config",
        sa.Column(
            "cash_flow_method", sa.String(16), nullable=False,
            server_default="DIRECT",
        ),
    )
    op.add_column(
        "entity_report_config",
        sa.Column(
            "cash_account_prefixes", sa.JSON(), nullable=False,
            server_default=sa.text(
                "'[\"50\",\"51\",\"52\",\"53\",\"55\",\"56\",\"57\"]'::json"
            ),
        ),
    )
    op.add_column(
        "entity_report_config",
        sa.Column(
            "treasury_balance_prefixes", sa.JSON(), nullable=False,
            server_default=sa.text(
                "'[\"50\",\"51\",\"52\",\"53\",\"55\",\"56\",\"57\","
                "\"590\",\"591\",\"592\",\"593\",\"595\"]'::json"
            ),
        ),
    )
    op.add_column(
        "entity_report_config",
        sa.Column(
            "cash_flow_rules", sa.JSON(), nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )


def downgrade() -> None:
    op.drop_column("entity_report_config", "cash_flow_rules")
    op.drop_column("entity_report_config", "treasury_balance_prefixes")
    op.drop_column("entity_report_config", "cash_account_prefixes")
    op.drop_column("entity_report_config", "cash_flow_method")