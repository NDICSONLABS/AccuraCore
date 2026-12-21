"""Create the python-accounting engine schema.

The engine schema was previously created only by integration fixtures. Production
migrations must create it explicitly. This migration is tracked; application
startup still never creates schema.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-17
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from python_accounting.models import Base as AccountingBase

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    AccountingBase.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    AccountingBase.metadata.drop_all(bind=bind)