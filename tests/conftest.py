from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import Engine
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.modules.accounting.infrastructure.sqlalchemy import models as accounting_models
from accura.modules.audit.infrastructure import persistence as audit_models
from accura.modules.identity.infrastructure.sqlalchemy import models as identity_models
from accura.modules.organization.infrastructure.sqlalchemy import models as organization_models
from accura.platform import idempotency, outbox
from accura.platform.database.base import Base
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_engine

_MODEL_MODULES = (
    accounting_models,
    audit_models,
    identity_models,
    organization_models,
    idempotency,
    outbox,
)


@pytest.fixture(scope="session", autouse=True)
def _postgres_schema() -> None:
    """PostgreSQL schema comes from Alembic, never create_all."""
    url = os.environ.get("TEST_DATABASE_URL", "")
    if url.startswith("postgresql"):
        prepare_test_database(url)


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    pg = os.environ.get("TEST_DATABASE_URL")
    if pg:
        return pg
    return f"sqlite+pysqlite:///{tmp_path}/test.db"


@pytest.fixture(autouse=True)
def _sqlite_schema(database_url: str) -> None:
    """SQLite is a disposable fast path; migrations use PG-only DDL (0005)."""
    if database_url.startswith("postgresql"):
        return
    assert _MODEL_MODULES
    engine = sa.create_engine(database_url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()


@pytest.fixture
def app_settings(database_url: str) -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL=database_url,
        SECRET_KEY="test-secret-key-0123456789abcdef",
    )


@pytest.fixture
def test_app(app_settings: Settings) -> TestApp:
    app = create_app(app_settings.model_dump(by_alias=True))
    return TestApp(app)


@pytest.fixture
def db_engine(app_settings: Settings) -> Iterator[Engine]:
    engine = build_engine(app_settings)
    yield engine
    engine.dispose()
