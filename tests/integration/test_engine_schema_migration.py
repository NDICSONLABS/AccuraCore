from __future__ import annotations

import os

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.platform.database.migrations import upgrade_to_head
from accura.shared_kernel.ids import generate_uuid


def test_engine_schema_is_created_by_migrations() -> None:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("migration proof requires TEST_DATABASE_URL pointing at PostgreSQL")

    base = make_url(url)
    dbname = f"accura_engine_migration_{generate_uuid()[:8]}_test"
    admin = sa.create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    scratch_url = base.set(database=dbname)
    scratch_engine = None
    try:
        with admin.connect() as conn:
            conn.execute(sa.text(f'CREATE DATABASE "{dbname}"'))

        upgrade_to_head(scratch_url.render_as_string(hide_password=False))

        scratch_engine = sa.create_engine(scratch_url)
        inspector = sa.inspect(scratch_engine)
        for table_name in harness.engine_metadata().tables:
            assert inspector.has_table(table_name), table_name
    finally:
        if scratch_engine is not None:
            scratch_engine.dispose()
        with admin.connect() as conn:
            conn.execute(
                sa.text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": dbname},
            )
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{dbname}"'))
        admin.dispose()
