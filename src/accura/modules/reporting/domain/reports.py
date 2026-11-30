from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from accura.modules.reporting.domain.errors import InvalidDateRangeError

ZERO = Decimal("0")


def validate_range(start_date: date, end_date: date) -> None:
    if end_date < start_date:
        raise InvalidDateRangeError("End date must not precede start date.")


def split_net(net: Decimal) -> tuple[Decimal, Decimal]:
    """Positive net is a debit balance; negative net is a credit balance."""
    if net >= ZERO:
        return net, ZERO
    return ZERO, -net


@dataclass(frozen=True)
class ReportAccount:
    account_id: str
    account_code: str
    account_name: str
    account_type: str


@dataclass(frozen=True)
class AccountSums:
    account: ReportAccount
    opening_debit: Decimal
    opening_credit: Decimal
    movement_debit: Decimal
    movement_credit: Decimal


@dataclass(frozen=True)
class TrialBalanceRow:
    account_id: str
    account_code: str
    account_name: str
    account_type: str
    opening_debit: Decimal
    opening_credit: Decimal
    movement_debit: Decimal
    movement_credit: Decimal
    closing_debit: Decimal
    closing_credit: Decimal


@dataclass(frozen=True)
class TrialBalanceTotals:
    opening_debit: Decimal
    opening_credit: Decimal
    movement_debit: Decimal
    movement_credit: Decimal
    closing_debit: Decimal
    closing_credit: Decimal

    def opening_balanced(self) -> bool:
        return self.opening_debit == self.opening_credit

    def movement_balanced(self) -> bool:
        return self.movement_debit == self.movement_credit

    def closing_balanced(self) -> bool:
        return self.closing_debit == self.closing_credit

    def balanced(self) -> bool:
        return self.opening_balanced() and self.movement_balanced() and self.closing_balanced()


@dataclass(frozen=True)
class TrialBalance:
    entity_id: str
    currency_code: str
    start_date: date
    end_date: date
    rows: list[TrialBalanceRow]
    totals: TrialBalanceTotals
    generated_at: datetime


def build_trial_balance_row(sums: AccountSums) -> TrialBalanceRow:
    opening_net = sums.opening_debit - sums.opening_credit
    closing_net = opening_net + sums.movement_debit - sums.movement_credit
    closing_debit, closing_credit = split_net(closing_net)
    return TrialBalanceRow(
        account_id=sums.account.account_id,
        account_code=sums.account.account_code,
        account_name=sums.account.account_name,
        account_type=sums.account.account_type,
        opening_debit=sums.opening_debit,
        opening_credit=sums.opening_credit,
        movement_debit=sums.movement_debit,
        movement_credit=sums.movement_credit,
        closing_debit=closing_debit,
        closing_credit=closing_credit,
    )


def row_is_empty(row: TrialBalanceRow) -> bool:
    return (
        row.opening_debit == ZERO
        and row.opening_credit == ZERO
        and row.movement_debit == ZERO
        and row.movement_credit == ZERO
    )


def sum_trial_balance(rows: list[TrialBalanceRow]) -> TrialBalanceTotals:
    return TrialBalanceTotals(
        opening_debit=sum((r.opening_debit for r in rows), ZERO),
        opening_credit=sum((r.opening_credit for r in rows), ZERO),
        movement_debit=sum((r.movement_debit for r in rows), ZERO),
        movement_credit=sum((r.movement_credit for r in rows), ZERO),
        closing_debit=sum((r.closing_debit for r in rows), ZERO),
        closing_credit=sum((r.closing_credit for r in rows), ZERO),
    )


@dataclass(frozen=True)
class LedgerMovement:
    journal_id: str
    journal_reference: str
    entry_date: date
    narration: str
    debit: Decimal
    credit: Decimal


@dataclass(frozen=True)
class LedgerEntry:
    journal_id: str
    journal_reference: str
    entry_date: date
    narration: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


@dataclass(frozen=True)
class GeneralLedger:
    entity_id: str
    account_id: str
    account_code: str
    account_name: str
    currency_code: str
    start_date: date
    end_date: date
    opening_balance: Decimal
    closing_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    total_rows: int
    limit: int
    offset: int
    entries: list[LedgerEntry]
    generated_at: datetime
