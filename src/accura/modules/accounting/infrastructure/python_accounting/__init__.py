"""Only package in the codebase permitted to import python-accounting.

Importing this package re-scopes the library's global ORM Session listeners to
AccountingSession (ADR-0001 CT-02). This side effect is deliberate and documented;
without it, importing the library breaks every application session in the process.
"""

from __future__ import annotations

from accura.modules.accounting.infrastructure.python_accounting.listener_scope import (
    scope_listeners_to_accounting_session,
)

scope_listeners_to_accounting_session()

__all__ = ["scope_listeners_to_accounting_session"]
