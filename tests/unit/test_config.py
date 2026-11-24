from __future__ import annotations

import pytest
from pydantic import ValidationError

from accura.config import Settings


def test_prod_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="prod",
            DATABASE_URL="postgresql+psycopg://u:p@h/db",
            SECRET_KEY="CHANGE_ME",
            SESSION_COOKIE_SECURE=True,
        )


def test_prod_requires_psycopg_url() -> None:
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="prod",
            DATABASE_URL="sqlite+pysqlite:///:memory:",
            SECRET_KEY="x" * 40,
            SESSION_COOKIE_SECURE=True,
        )


def test_dev_allows_sqlite() -> None:
    s = Settings(APP_ENV="test", DATABASE_URL="sqlite+pysqlite:///:memory:", SECRET_KEY="x")
    assert s.app_env == "test"
