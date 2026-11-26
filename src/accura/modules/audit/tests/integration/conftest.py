from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from accura.platform.database.migrations import prepare_test_database


@pytest.fixture
def audit_session() -> Iterator[Session]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("audit integration tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    connection = engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, autoflush=True, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        if outer.is_active:
            outer.rollback()
        connection.close()
        engine.dispose()
