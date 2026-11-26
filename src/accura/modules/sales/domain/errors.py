from __future__ import annotations

from accura.shared_kernel.errors import DomainError


class SalesError(DomainError):
    """Base exception for sales domain violations."""


class InvoiceStateError(SalesError):
    """Requested transition is not allowed from the current status."""


class SeparationOfDutiesError(SalesError):
    """Creator may not approve their own invoice when approval is required."""


class PostingConfigMissingError(SalesError):
    """Posting accounts are not configured for this entity."""
