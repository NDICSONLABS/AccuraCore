from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from accura.modules.accounting.application.ports import LedgerQueryRepository
from accura.modules.accounting.domain.ledger_query import (
    AccountActivity,
    AccountIdentity,
    JournalLineRecord,
    LedgerMovement,
)
from accura.shared_kernel.errors import ValidationError


class LedgerQueryService:
    """Read-only ledger queries published for other modules (option B).

    Returns accounting-owned DTOs. Callers adapt them; accounting models and
    sessions never leave this module.
    """

    def __init__(self, queries: LedgerQueryRepository) -> None:
        self._queries = queries

    def account_activity(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountActivity]:
        self._validate_range(start_date, end_date)
        return self._queries.account_activity(entity_id, start_date, end_date)

    def account_identity(self, entity_id: str, account_id: str) -> AccountIdentity | None:
        return self._queries.account_identity(entity_id, account_id)

    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal:
        return self._queries.opening_net(entity_id, account_id, before)

    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]:
        self._validate_range(start_date, end_date)
        return self._queries.movements(entity_id, account_id, start_date, end_date)

    @staticmethod
    def _validate_range(start_date: date, end_date: date) -> None:
        if end_date < start_date:
            raise ValidationError("End date must not precede start date.")

    def journal_lines(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[JournalLineRecord]:
        self._validate_range(start_date, end_date)
        return self._queries.journal_lines(entity_id, start_date, end_date)
