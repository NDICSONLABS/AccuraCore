"""Template roles follow the live permission catalog.

permissions IS NULL  -> resolve from identity DEFAULT_ROLES at read time
permissions = [...]  -> explicit custom snapshot

Safe because no role-editing use case exists yet: every row was seeded from a
template, and create_role rejects duplicate names within an org, so custom roles
cannot occupy template names.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-26
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TEMPLATE_NAMES = ("admin", "accountant", "approver", "viewer")


def upgrade() -> None:
    op.alter_column("roles", "permissions", existing_type=sa.JSON(), nullable=True)
    names = ", ".join(f"'{n}'" for n in _TEMPLATE_NAMES)
    op.execute(f"UPDATE roles SET permissions = NULL WHERE name IN ({names})")


def downgrade() -> None:
    raise RuntimeError(
        "0006 is not reversible: historical template snapshots were discarded and "
        "cannot be reconstructed. Restore from backup instead."
    )