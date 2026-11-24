from __future__ import annotations

from python_accounting.database.event_listeners import EventListenersMixin
from python_accounting.database.session import AccountingSession
from sqlalchemy import event
from sqlalchemy.orm import Session

# Verified in python-accounting 2.1.0 source: these are registered on the GLOBAL
# sqlalchemy.orm.Session class at import time, so they would also fire for
# identity/organization sessions (which have no `entity` and no `entity_id`).
_TARGETS: tuple[tuple[str, str], ...] = (
    ("do_orm_execute", "_add_filtering_criteria"),
    ("transient_to_pending", "_set_session_entity"),
    ("transient_to_pending", "_set_object_index"),
    ("before_flush", "_validate_model"),
)


def scope_listeners_to_accounting_session() -> None:
    """Move engine listeners from Session to AccountingSession. Idempotent.

    AccountingSession is a Session subclass, so engine behaviour is preserved for
    engine sessions while application sessions are left untouched.
    Documented intervention required by ADR-0001 CT-02.
    """
    for identifier, name in _TARGETS:
        fn = getattr(EventListenersMixin, name, None)
        if fn is None:
            continue
        if event.contains(Session, identifier, fn):
            event.remove(Session, identifier, fn)
        if not event.contains(AccountingSession, identifier, fn):
            event.listen(AccountingSession, identifier, fn)


def listener_report() -> dict[str, dict[str, bool]]:
    """Structural evidence for CT-02."""
    report: dict[str, dict[str, bool]] = {}
    for identifier, name in _TARGETS:
        fn = getattr(EventListenersMixin, name, None)
        if fn is None:
            continue
        report[name] = {
            "on_global_session": bool(event.contains(Session, identifier, fn)),
            "on_accounting_session": bool(event.contains(AccountingSession, identifier, fn)),
        }
    return report
