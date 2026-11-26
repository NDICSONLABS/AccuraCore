from __future__ import annotations

from sqlalchemy.orm import Session

from accura.modules.audit.domain.events import AuditEvent
from accura.modules.audit.infrastructure.persistence import SqlAlchemyAuditStore
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.ids import generate_uuid


def test_append_only_and_ordered(audit_session: Session) -> None:
    store = SqlAlchemyAuditStore(audit_session)
    entity_id = generate_uuid()
    first = AuditEvent(
        generate_uuid(),
        entity_id,
        "actor",
        "journal.posted",
        "journal",
        generate_uuid(),
        utc_now(),
        {"n": 1},
        None,
    )
    second = AuditEvent(
        generate_uuid(),
        entity_id,
        "actor",
        "journal.reversed",
        "journal",
        generate_uuid(),
        utc_now(),
        {"n": 2},
        None,
    )
    store.append(first)
    store.append(second)

    events = store.list_for_entity(entity_id)
    assert [e.action for e in events] == ["journal.posted", "journal.reversed"]
    assert not hasattr(store, "update")
    assert not hasattr(store, "delete")
