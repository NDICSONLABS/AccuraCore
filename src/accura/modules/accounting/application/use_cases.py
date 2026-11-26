from __future__ import annotations

from dataclasses import dataclass

from accura.modules.accounting.application.manage_accounts import ManageAccounts
from accura.modules.accounting.application.manage_journals import ManageJournals
from accura.modules.accounting.application.manage_periods import ManagePeriods


@dataclass(frozen=True)
class AccountingUseCases:
    """Container of constructed use cases (no forwarding methods)."""

    accounts: ManageAccounts
    periods: ManagePeriods
    journals: ManageJournals
