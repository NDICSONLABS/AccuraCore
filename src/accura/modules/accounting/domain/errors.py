from __future__ import annotations

from accura.shared_kernel.errors import DomainError


class AccountingError(DomainError):
    """
    Base exception for accounting domain violations.
    Stable application error for any accounting-engine failure.
    """


class AccountNotFoundError(AccountingError):
    pass


class PeriodNotFoundError(AccountingError):
    pass


class JournalNotFoundError(AccountingError):
    pass


class UnbalancedJournalError(AccountingError):
    """
    Debits must equal credits.
    Journal lines do not form a valid balanced entry.
    """


class PeriodClosedError(AccountingError):
    """
    Cannot post to a closed or locked period.
    Posting rejected because the accounting period is closed.
    """


class DraftJournalImmutableError(AccountingError):
    """Posted journals cannot be modified."""


class PostedJournalImmutableError(AccountingError):
    """
    Posted journals cannot be deleted or unposted.
    A posted journal may not be modified.
    """


class InvalidPostingDateError(AccountingError):
    """Posting date is not acceptable for the target period."""


class AmountOutOfRangeError(AccountingError):
    """Amount exceeds the engine's storable magnitude (DECIMAL(13,4), D-09)."""


class EngineConfigurationError(AccountingError):
    """Engine entity/session context is missing or inconsistent."""


class AccountingEngineError(AccountingError):
    """Stable application error for any accounting-engine failure."""
