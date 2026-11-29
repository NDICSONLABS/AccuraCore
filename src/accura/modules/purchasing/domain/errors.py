from __future__ import annotations

from accura.shared_kernel.errors import DomainError


class PurchasingError(DomainError):
    """Base exception for purchasing domain violations."""


class BillStateError(PurchasingError):
    """Requested transition is not allowed from the current bill status."""


class DebitNoteStateError(PurchasingError):
    """Requested transition is not allowed from the current debit note status."""


class PurchasingSeparationOfDutiesError(PurchasingError):
    """The creator may not approve their own purchasing document."""


class PurchasingPostingConfigMissingError(PurchasingError):
    """Posting accounts are not configured for this entity."""


class DebitLimitExceededError(PurchasingError):
    """Debit note would reduce the bill below zero."""


class PaymentStateError(PurchasingError):
    """Requested transition is not allowed from the current payment status."""


class PaymentAllocationError(PurchasingError):
    """Allocation exceeds the payment remainder or the bill outstanding balance."""
