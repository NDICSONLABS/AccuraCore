from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from accura.modules.accounting.infrastructure.python_accounting import harness
from accura.platform.database.migrations import prepare_test_database


@pytest.fixture(scope="session")
def contract_engine() -> Iterator[tuple[Engine, harness.EngineFixture]]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("contract tests require TEST_DATABASE_URL pointing at PostgreSQL")
    prepare_test_database(url)
    harness.configure_engine_for_tests()
    engine = create_engine(url)
    harness.engine_metadata().create_all(engine)
    harness.ProbeBase.metadata.create_all(engine)
    fixture = harness.bootstrap_entity(engine)
    yield engine, fixture
    engine.dispose()


@pytest.fixture
def app_session(contract_engine: tuple[Engine, harness.EngineFixture]) -> Iterator[Session]:
    engine, _ = contract_engine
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
