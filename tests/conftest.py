from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from webtest import TestApp

from accura.bootstrap import create_app
from accura.config import Settings
from accura.platform.database.session import build_engine


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    pg = os.environ.get("TEST_DATABASE_URL")
    if pg:
        return pg
    return f"sqlite+pysqlite:///{tmp_path}/test.db"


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
