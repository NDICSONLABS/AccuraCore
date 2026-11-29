from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.modules.accounting.public import ensure_engine_schema
from accura.platform.database.migrations import prepare_test_database


@pytest.fixture(scope="session")
def purchasing_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("purchasing integration tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def api(purchasing_engine: Engine) -> TestApp:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=purchasing_engine.url.render_as_string(hide_password=False),
        SECRET_KEY="test-secret-key-0123456789abcdef",
    )
    return TestApp(create_app(settings.model_dump(by_alias=True)))
