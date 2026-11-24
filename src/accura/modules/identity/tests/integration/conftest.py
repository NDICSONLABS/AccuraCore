from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from accura.config import Settings
from accura.modules.identity.infrastructure.sqlalchemy.models import UserModel
from accura.platform.database.session import build_engine


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    """Rollback-isolated session; honors TEST_DATABASE_URL. Never drops tables."""
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite+pysqlite:///{tmp_path}/identity.db"
    settings = Settings(
        APP_ENV="test", DATABASE_URL=url, SECRET_KEY="test-secret-key-0123456789abcdef"
    )
    engine = build_engine(settings)
    UserModel.metadata.create_all(engine)
    connection = engine.connect()
    outer = connection.begin()
    s = Session(bind=connection, autoflush=True, expire_on_commit=False)
    try:
        yield s
    finally:
        s.close()
        outer.rollback()
        connection.close()
        engine.dispose()
