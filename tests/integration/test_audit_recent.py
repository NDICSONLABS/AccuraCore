from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine

from accura.modules.audit.domain.events import AuditEvent
from accura.modules.audit.infrastructure.persistence import (
    MAX_RECENT_EVENTS,
    SqlAlchemyAuditStore,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid

BASE = datetime(2026, 1, 1, tzinfo=UTC)


def _event(entity_id: str, action: str, when: datetime) -> AuditEvent:
    return AuditEvent(
        id=generate_uuid(),
        entity_id=entity_id,
        actor_user_id="u1",
        action=action,
        resource_type="journal",
        resource_id="r1",
        occurred_at=when,
        payload={},
        correlation_id=None,
    )


def _seed(engine: Engine, entity_id: str, count: int) -> None:
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        store = SqlAlchemyAuditStore(s)
        for index in range(count):
            store.append(_event(entity_id, f"action.{index}", BASE + timedelta(minutes=index)))


def test_recent_returns_newest_first(db_engine: Engine) -> None:
    entity_id = generate_uuid()
    _seed(db_engine, entity_id, 5)
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        recent = SqlAlchemyAuditStore(s).list_recent(entity_id, 3)
    assert [event.action for event in recent] == ["action.4", "action.3", "action.2"]


def test_recent_is_scoped_to_one_entity(db_engine: Engine) -> None:
    mine = generate_uuid()
    other = generate_uuid()
    _seed(db_engine, mine, 2)
    _seed(db_engine, other, 4)
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        recent = SqlAlchemyAuditStore(s).list_recent(mine, 10)
    assert len(recent) == 2
    assert all(event.entity_id == mine for event in recent)


def test_recent_on_empty_entity_is_empty(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        assert SqlAlchemyAuditStore(s).list_recent(generate_uuid(), 10) == []


def test_recent_limit_is_validated(db_engine: Engine) -> None:
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        store = SqlAlchemyAuditStore(s)
        for limit in (0, -1, MAX_RECENT_EVENTS + 1):
            with pytest.raises(ValidationError):
                store.list_recent(generate_uuid(), limit)


def test_full_history_read_remains_ascending(db_engine: Engine) -> None:
    entity_id = generate_uuid()
    _seed(db_engine, entity_id, 4)
    factory = build_session_factory(db_engine)
    with session_scope(factory) as s:
        store = SqlAlchemyAuditStore(s)
        history = store.list_for_entity(entity_id)
        recent = store.list_recent(entity_id, 4)
    assert [event.action for event in history] == [
        "action.0",
        "action.1",
        "action.2",
        "action.3",
    ]
    assert [event.action for event in recent] == list(reversed([e.action for e in history]))
