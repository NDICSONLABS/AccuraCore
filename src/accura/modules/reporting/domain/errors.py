from __future__ import annotations

from accura.shared_kernel.errors import DomainError


class ReportingError(DomainError):
    """Base exception for reporting violations."""


class InvalidDateRangeError(ReportingError):
    """Report end date precedes its start date."""


class AccountNotInEntityError(ReportingError):
    """Requested account does not belong to the authorized entity."""
