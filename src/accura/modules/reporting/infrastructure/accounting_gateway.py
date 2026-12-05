from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from accura.modules.accounting.public import JournalLineRecord, LedgerQueryService
from accura.modules.reporting.domain.reports import (
    AccountSums,
    LedgerMovement,
    ReportAccount,
)


class AccountingLedgerSource:
    """Adapts accounting-owned ledger DTOs into reporting's read port."""

    def __init__(self, service: LedgerQueryService) -> None:
        self._service = service

    def account_sums(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[AccountSums]:
        return [
            AccountSums(
                account=ReportAccount(
                    account_id=activity.account.account_id,
                    account_code=activity.account.account_code,
                    account_name=activity.account.account_name,
                    account_type=activity.account.account_type.value,
                ),
                opening_debit=activity.opening_debit,
                opening_credit=activity.opening_credit,
                movement_debit=activity.movement_debit,
                movement_credit=activity.movement_credit,
            )
            for activity in self._service.account_activity(entity_id, start_date, end_date)
        ]

    def account_identity(self, entity_id: str, account_id: str) -> ReportAccount | None:
        identity = self._service.account_identity(entity_id, account_id)
        if identity is None:
            return None
        return ReportAccount(
            account_id=identity.account_id,
            account_code=identity.account_code,
            account_name=identity.account_name,
            account_type=identity.account_type.value,
        )

    def opening_net(self, entity_id: str, account_id: str, before: date) -> Decimal:
        return self._service.opening_net(entity_id, account_id, before)

    def movements(
        self, entity_id: str, account_id: str, start_date: date, end_date: date
    ) -> Sequence[LedgerMovement]:
        return [
            LedgerMovement(
                journal_id=movement.journal_id,
                journal_reference=movement.journal_reference,
                entry_date=movement.entry_date,
                narration=movement.narration,
                debit=movement.debit,
                credit=movement.credit,
            )
            for movement in self._service.movements(entity_id, account_id, start_date, end_date)
        ]

    def journal_lines(
        self, entity_id: str, start_date: date, end_date: date
    ) -> Sequence[JournalLineRecord]:
        return self._service.journal_lines(entity_id, start_date, end_date)
