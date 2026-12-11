from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from accura.modules.reporting.domain.reports import ZERO, AccountSums
from accura.modules.reporting.domain.statements import (
    BalanceDirection,
    StatementLine,
)

CONTRA_PREFIXES = ("28", "29", "39", "49", "59")


def is_contra(account_code: str) -> bool:
    """Amortisation and impairment accounts reduce the gross carrying amount."""
    return any(account_code.startswith(prefix) for prefix in CONTRA_PREFIXES)


def gross_and_contra(line: StatementLine, sums: Sequence[AccountSums]) -> tuple[Decimal, Decimal]:
    """Split an actif line into Brut and Amortissements/Dépréciations.

    Applies the same pattern matching and balance-direction filter as the net
    computation, so gross + contra always equals the reported net amount.
    Contra is returned as a non-positive figure, matching the template.
    """
    gross = ZERO
    contra = ZERO
    for item in sums:
        code = item.account.account_code
        pattern = next((p for p in line.patterns if p.matches(code)), None)
        if pattern is None:
            continue
        net = item.opening_debit - item.opening_credit + item.movement_debit - item.movement_credit
        if pattern.direction is BalanceDirection.DEBIT and net <= ZERO:
            continue
        if pattern.direction is BalanceDirection.CREDIT and net >= ZERO:
            continue
        if is_contra(code):
            contra += net
        else:
            gross += net
    return gross, contra
