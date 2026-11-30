from __future__ import annotations

from datetime import date

from accura.modules.reporting.application.ports import EntityDirectory, LedgerSource
from accura.modules.reporting.domain.errors import AccountNotInEntityError
from accura.modules.reporting.domain.reports import (
    ZERO,
    GeneralLedger,
    LedgerEntry,
    TrialBalance,
    build_trial_balance_row,
    row_is_empty,
    sum_trial_balance,
    validate_range,
)
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError

MAX_PAGE_SIZE = 500


class ManageReports:
    def __init__(self, ledger: LedgerSource, entities: EntityDirectory) -> None:
        self._ledger = ledger
        self._entities = entities

    def trial_balance(self, entity_id: str, start_date: date, end_date: date) -> TrialBalance:
        """Six-column trial balance; all-zero accounts are omitted."""
        validate_range(start_date, end_date)
        sums = self._ledger.account_sums(entity_id, start_date, end_date)
        rows = [build_trial_balance_row(s) for s in sums]
        rows = [r for r in rows if not row_is_empty(r)]
        rows.sort(key=lambda r: r.account_code)
        return TrialBalance(
            entity_id=entity_id,
            currency_code=self._entities.currency_code(entity_id),
            start_date=start_date,
            end_date=end_date,
            rows=rows,
            totals=sum_trial_balance(rows),
            generated_at=utc_now(),
        )

    def general_ledger(
        self,
        entity_id: str,
        account_id: str,
        start_date: date,
        end_date: date,
        limit: int = 100,
        offset: int = 0,
    ) -> GeneralLedger:
        """Chronological account detail with a continuous running balance.

        Running balance is computed across the full ordered movement set, then the
        requested page is sliced, so balances remain continuous across pages.
        """
        validate_range(start_date, end_date)
        if limit < 1 or limit > MAX_PAGE_SIZE:
            raise ValidationError(f"limit must be between 1 and {MAX_PAGE_SIZE}.")
        if offset < 0:
            raise ValidationError("offset must not be negative.")
        identity = self._ledger.account_identity(entity_id, account_id)
        if identity is None:
            raise AccountNotInEntityError("Account not found in this entity.")
        opening = self._ledger.opening_net(entity_id, account_id, start_date)
        movements = self._ledger.movements(entity_id, account_id, start_date, end_date)

        running = opening
        total_debit = ZERO
        total_credit = ZERO
        page: list[LedgerEntry] = []
        for index, movement in enumerate(movements):
            running = running + movement.debit - movement.credit
            total_debit = total_debit + movement.debit
            total_credit = total_credit + movement.credit
            if offset <= index < offset + limit:
                page.append(
                    LedgerEntry(
                        journal_id=movement.journal_id,
                        journal_reference=movement.journal_reference,
                        entry_date=movement.entry_date,
                        narration=movement.narration,
                        debit=movement.debit,
                        credit=movement.credit,
                        running_balance=running,
                    )
                )
        return GeneralLedger(
            entity_id=entity_id,
            account_id=account_id,
            account_code=identity.account_code,
            account_name=identity.account_name,
            currency_code=self._entities.currency_code(entity_id),
            start_date=start_date,
            end_date=end_date,
            opening_balance=opening,
            closing_balance=running,
            total_debit=total_debit,
            total_credit=total_credit,
            total_rows=len(movements),
            limit=limit,
            offset=offset,
            entries=page,
            generated_at=utc_now(),
        )
