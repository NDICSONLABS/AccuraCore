from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Protocol

from accura.modules.reporting.domain.reports import (
    AccountSums,
    LedgerMovement,
    ReportAccount,
)


class LedgerSource(Protocol):
    """Reporting's read port. Implemented by an adapter over accounting.public."""

    def account_sums(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountSums]: ...
    def account_identity(self, entity_id: str, account_id: str) -> ReportAccount | None: ...
    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal: ...
    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]: ...


class EntityDirectory(Protocol):
    def currency_code(self, entity_id: str) -> str: ...
