from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

_PREPARED: set[str] = set()


def _project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def upgrade_to_head(url: str) -> None:
    """Run migrations against an explicit URL."""
    root = _project_root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")


def prepare_test_database(url: str) -> None:
    """Reset a DEDICATED test database to a migration-owned schema, then migrate.

    Test schema must come from Alembic, never create_all. Refuses any database whose
    name does not end with '_test'. Terminates other backends on that database first,
    so a lingering IDE/pool connection cannot block the reset. Idempotent per process.
    Run one test process per test database.
    """
    if url in _PREPARED:
        return
    engine = sa.create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        dbname = engine.url.database or ""
        if not dbname.endswith("_test"):
            raise RuntimeError(
                f"Refusing to reset non-test database {dbname!r}; "
                "TEST_DATABASE_URL must point at a dedicated *_test database."
            )
        with engine.connect() as conn:
            conn.execute(
                sa.text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": dbname},
            )
            conn.execute(sa.text("DROP SCHEMA public CASCADE"))
            conn.execute(sa.text("CREATE SCHEMA public"))
    finally:
        engine.dispose()
    upgrade_to_head(url)
    _PREPARED.add(url)
