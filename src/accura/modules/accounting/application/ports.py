from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import Account
from accura.modules.accounting.domain.journals import Journal
from accura.modules.accounting.domain.ledger_query import (
    AccountActivity,
    AccountIdentity,
    JournalLineRecord,
    LedgerMovement,
)
from accura.modules.accounting.domain.periods import Period


class AccountRepository(Protocol):
    def save(self, account: Account) -> None: ...
    def get(self, account_id: str) -> Account | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Account]: ...


class PeriodRepository(Protocol):
    def save(self, period: Period) -> None: ...
    def get(self, period_id: str) -> Period | None: ...
    def find_active_for_date(self, entity_id: str, target: date) -> Period | None: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Period]: ...


class JournalRepository(Protocol):
    def save(self, journal: Journal) -> None: ...
    def get(self, journal_id: str) -> Journal | None: ...
    def get_for_update(self, journal_id: str) -> Journal | None: ...
    def has_reversal(self, journal_id: str) -> bool: ...
    def list_by_entity(self, entity_id: str) -> Sequence[Journal]: ...


class AccountingGateway(Protocol):
    """Translates app concepts to the accounting engine (id mapping owned by app)."""

    def ensure_engine_account(
        self, session: Session, account: Account, currency_code: str
    ) -> int: ...

    def post_journal(
        self,
        session: Session,
        journal: Journal,
        currency_code: str,
        engine_account_ids: dict[str, int],
    ) -> str: ...


class EntityDirectory(Protocol):
    def get_currency_code(self, entity_id: str) -> str: ...


class LedgerQueryRepository(Protocol):
    def account_activity(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountActivity]: ...
    def account_identity(self, entity_id: str, account_id: str) -> AccountIdentity | None: ...
    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal: ...
    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]: ...

    def journal_lines(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[JournalLineRecord]: ...
