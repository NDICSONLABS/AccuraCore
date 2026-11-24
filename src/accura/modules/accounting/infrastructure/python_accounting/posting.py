from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from python_accounting.models import LineItem
from python_accounting.transactions import JournalEntry

from accura.modules.accounting.domain.errors import AmountOutOfRangeError
from accura.modules.accounting.infrastructure.python_accounting.errors_map import (
    map_engine_error,
)

# Verified on PostgreSQL: DECIMAL(13,4) rejects |amount| >= 10^9
# (psycopg.errors.NumericValueOutOfRange). Guard before touching the database so a
# rejected amount never aborts the surrounding transaction. See D-09.
MAX_STORABLE_AMOUNT = Decimal("999999999.9999")


def post_two_line_journal(
    acc: object,
    *,
    entity_id: int,
    main_account_id: int,
    line_account_id: int,
    amount: Decimal,
    when: datetime,
    narration: str,
) -> str:
    """Minimal spike posting: one credited main account, one debited line account."""
    if not amount.is_finite() or abs(amount) > MAX_STORABLE_AMOUNT:
        raise AmountOutOfRangeError(
            f"Amount {amount} exceeds engine capacity {MAX_STORABLE_AMOUNT}."
        )
    try:
        journal = JournalEntry(
            narration=narration,
            transaction_date=when,
            account_id=main_account_id,
            entity_id=entity_id,
        )
        acc.add(journal)  # type: ignore[attr-defined]
        acc.flush()  # type: ignore[attr-defined]
        line = LineItem(
            narration=narration,
            account_id=line_account_id,
            amount=amount,
            entity_id=entity_id,
        )
        acc.add(line)  # type: ignore[attr-defined]
        acc.flush()  # type: ignore[attr-defined]
        journal.line_items.add(line)
        acc.add(journal)  # type: ignore[attr-defined]
        journal.post(acc)
        reference: str = journal.transaction_no
        return reference
    except Exception as exc:
        raise map_engine_error(exc) from exc
