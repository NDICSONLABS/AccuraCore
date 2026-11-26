from __future__ import annotations

from python_accounting.models import Base as AccountingBase
from sqlalchemy import Engine


def ensure_engine_schema(engine: Engine) -> None:
    """Create engine tables if absent.

    Integration-fixture support only. The engine schema is not yet migration-managed
    (tracked); this must never run at application startup.
    """
    AccountingBase.metadata.create_all(engine)
