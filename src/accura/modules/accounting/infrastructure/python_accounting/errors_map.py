from __future__ import annotations

from python_accounting.exceptions import (
    AdjustingReportingPeriodError,
    ClosedReportingPeriodError,
    InvalidTransactionDateError,
    InvalidTransactionTypeError,
    MissingEntityError,
    MissingLineItemError,
    PostedTransactionError,
    RedundantTransactionError,
    SessionEntityError,
)
from sqlalchemy.exc import DataError

from accura.modules.accounting.domain.errors import (
    AccountingEngineError,
    AccountingError,
    AmountOutOfRangeError,
    EngineConfigurationError,
    InvalidPostingDateError,
    PeriodClosedError,
    PostedJournalImmutableError,
    UnbalancedJournalError,
)


def map_engine_error(exc: Exception) -> AccountingError:
    """Library and driver exceptions never escape the adapter."""
    if isinstance(exc, AccountingError):
        return exc
    if isinstance(exc, ClosedReportingPeriodError):
        return PeriodClosedError(str(exc))
    if isinstance(exc, AdjustingReportingPeriodError | InvalidTransactionDateError):
        return InvalidPostingDateError(str(exc))
    if isinstance(exc, PostedTransactionError):
        return PostedJournalImmutableError(str(exc))
    if isinstance(
        exc, MissingLineItemError | RedundantTransactionError | InvalidTransactionTypeError
    ):
        return UnbalancedJournalError(str(exc))
    if isinstance(exc, MissingEntityError | SessionEntityError):
        return EngineConfigurationError(str(exc))
    if isinstance(exc, DataError):
        return AmountOutOfRangeError(str(exc))
    return AccountingEngineError(str(exc))
