from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

import transaction
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from zope.sqlalchemy import register

from accura.config import Settings

logger = logging.getLogger(__name__)


def build_engine(settings: Settings) -> Engine:
    kwargs: dict[str, object] = {"echo": settings.db_echo, "pool_pre_ping": True}
    if settings.database_url.startswith("postgresql+psycopg"):
        kwargs["connect_args"] = {"connect_timeout": 5}
        kwargs["pool_recycle"] = 1800
        kwargs["pool_size"] = settings.db_pool_size
        kwargs["max_overflow"] = settings.db_max_overflow
    return create_engine(settings.database_url, **kwargs)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """autoflush=True: reads inside one unit of work must see prior writes.

    Use cases hand identifiers to other use cases (e.g. create user -> add membership);
    with autoflush disabled those reads miss pending rows.
    """
    return sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)


def check_database_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        return False


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Unit-of-work for CLI commands and background jobs (non-request)."""
    session = factory()
    register(session)
    try:
        yield session
        transaction.commit()
    except Exception:
        transaction.abort()
        raise
    finally:
        session.close()
