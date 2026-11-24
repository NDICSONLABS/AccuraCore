from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from python_accounting.database.session import AccountingSession
from python_accounting.models import Entity
from sqlalchemy.orm import Session
from zope.sqlalchemy import mark_changed


def open_accounting_session(app_session: Session, entity_uuid: str) -> AccountingSession:
    """
    Bind the engine session to the APPLICATION session's Connection.

    Bootstraps the engine Entity if it doesn't exist, using the app UUID as the name.

    SQLAlchemy joins an already-begun external transaction using a savepoint, so the
    library's internal session.commit() releases a savepoint instead of committing the
    outer transaction. The outer transaction stays owned by pyramid_tm / session_scope.
    """

    connection = app_session.connection()
    acc = AccountingSession(
        bind=connection, info={"include_deleted": False, "ignore_isolation": False}
    )
    entity = acc.query(Entity).filter_by(name=entity_uuid).first()
    if entity is None:
        entity = Entity(name=entity_uuid)
        acc.add(entity)
        acc.flush()
    acc.entity = entity
    return acc


@contextmanager
def engine_work(app_session: Session, entity_uuid: str) -> Iterator[AccountingSession]:
    """Required entry point for transactional engine work.

    Engine writes happen on the accounting session, so the zope-registered application
    session would otherwise look read-only and its transaction would never be committed
    (verified: CT-01b persisted zero rows). mark_changed is zope.sqlalchemy's documented
    API for writes performed outside the registered session's ORM unit of work.
    """

    acc = open_accounting_session(app_session, entity_uuid)
    try:
        yield acc
        mark_changed(app_session)
    finally:
        acc.close()


def naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)
