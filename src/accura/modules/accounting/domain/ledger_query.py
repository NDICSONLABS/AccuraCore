from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from accura.modules.accounting.domain.accounts import AccountType

ZERO = Decimal("0")


@dataclass(frozen=True)
class AccountIdentity:
    account_id: str
    account_code: str
    account_name: str
    account_type: AccountType


@dataclass(frozen=True)
class AccountActivity:
    """Raw posted-ledger sums for one account over a reporting window.

    Opening covers every posted journal dated before the window start.
    Movement covers posted journals inside the window, inclusive.
    Reversals are separate posted journals, so they appear in movements and net
    against the original naturally.
    """

    account: AccountIdentity
    opening_debit: Decimal
    opening_credit: Decimal
    movement_debit: Decimal
    movement_credit: Decimal

    def opening_net(self) -> Decimal:
        return self.opening_debit - self.opening_credit

    def closing_net(self) -> Decimal:
        return self.opening_net() + self.movement_debit - self.movement_credit

    def is_empty(self) -> bool:
        return (
            self.opening_debit == ZERO
            and self.opening_credit == ZERO
            and self.movement_debit == ZERO
            and self.movement_credit == ZERO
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
class JournalLineRecord:
    """One posted journal line, with its account code, for counterpart tracing."""

    journal_id: str
    journal_reference: str
    entry_date: date
    account_code: str
    debit: Decimal
    credit: Decimal
