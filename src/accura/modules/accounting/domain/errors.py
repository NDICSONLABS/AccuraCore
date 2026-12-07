from __future__ import annotations

from accura.shared_kernel.errors import DomainError


class AccountingError(DomainError):
    """Base exception for accounting domain violations."""


class AccountNotFoundError(AccountingError):
    pass


class PeriodNotFoundError(AccountingError):
    pass


class JournalNotFoundError(AccountingError):
    pass


class UnbalancedJournalError(AccountingError):
    """Debits must equal credits."""


class PeriodClosedError(AccountingError):
    """Cannot post to a closed or locked period."""


class DraftJournalImmutableError(AccountingError):
    """Posted journals cannot be modified."""


class PostedJournalImmutableError(AccountingError):
    """Posted journals cannot be deleted or unposted."""


class JournalAlreadyReversedError(AccountingError):
    """A posted journal may be reversed at most once."""


class AccountingEngineError(AccountingError):
    """Stable application error for any accounting-engine failure."""


class InvalidPostingDateError(AccountingEngineError):
    """Posting date is not acceptable for the target period."""


class AmountOutOfRangeError(AccountingEngineError):
    """Amount exceeds the engine's storable magnitude (DECIMAL(13,4), D-09)."""


class EngineConfigurationError(AccountingEngineError):
    """Engine entity/session context is missing or inconsistent."""


class PeriodOverlapError(AccountingError):
    """A period would overlap an existing period for the same entity."""


class PeriodStateError(AccountingError):
    """Requested transition is not allowed from the current period status."""


class ChartError(AccountingError):
    """The official chart source or its installation is invalid."""


class ChartExtensionError(AccountingError):
    """An entity-defined account code violates the extension rules."""


class AccountNotPostableError(AccountingError):
    """The account is a control node and cannot receive postings."""
