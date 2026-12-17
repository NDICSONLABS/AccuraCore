"""Restore the timestamp server defaults that 0021 omitted.

TimestampMixin declares server_default=func.now() on created_at and updated_at,
so the ORM omits them from INSERT and relies on the database. 0021 created the
columns NOT NULL without a default, making every insert fail.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-16
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Raw ALTER rather than op.alter_column: the columns use the project's
    # UtcDateTime type, which I have not read. Issuing only SET DEFAULT avoids
    # re-declaring a type I cannot verify. PostgreSQL-only, like the rest of
    # this migration chain.
    op.execute("ALTER TABLE user_preferences ALTER COLUMN created_at SET DEFAULT now()")
    op.execute("ALTER TABLE user_preferences ALTER COLUMN updated_at SET DEFAULT now()")


def downgrade() -> None:
    op.execute("ALTER TABLE user_preferences ALTER COLUMN created_at DROP DEFAULT")
    op.execute("ALTER TABLE user_preferences ALTER COLUMN updated_at DROP DEFAULT")