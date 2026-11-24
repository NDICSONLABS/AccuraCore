"""Baseline revision: establishes the Alembic version table.

No application tables exist yet. The python-accounting engine schema is introduced
in Phase 3 via reviewed autogenerate against the dual target_metadata in env.py.

Revision ID: 0001
Revises:
Create Date: 2026-11-24
"""
from __future__ import annotations

from collections.abc import Sequence

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass