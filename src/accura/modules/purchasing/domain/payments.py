from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

MAX_PAYMENT_AMOUNT = Decimal("999999999.9999")


class PaymentStatus(StrEnum):
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    POSTED = "POSTED"
    REVERSED = "REVERSED"


@dataclass(frozen=True)
class PaymentAllocation:
    id: str
    payment_id: str
    bill_id: str
    amount: Decimal

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValidationError("Allocation amount must be positive.")


@dataclass
class Payment:
    id: str
    entity_id: str
    supplier_id: str
    number: str
    payment_date: date
    currency_code: str
    amount: Decimal
    creator_user_id: str
    cash_account_id: str
    status: PaymentStatus
    reference: str | None = None
    approved_by_user_id: str | None = None
    approved_at: datetime | None = None
    prepayments_account_id: str | None = None
    allocations: list[PaymentAllocation] = field(default_factory=list)
    journal_id: str | None = None
    engine_reference: str | None = None
    reversal_journal_id: str | None = None
    official_number: str | None = None

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValidationError("Payment amount must be positive.")
        if self.amount > MAX_PAYMENT_AMOUNT:
            raise ValidationError("Payment amount exceeds storable capacity.")

    def allocated_total(self) -> Decimal:
        return sum((a.amount for a in self.allocations), Decimal("0"))

    def unallocated_amount(self) -> Decimal:
        return self.amount - self.allocated_total()
