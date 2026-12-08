from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

MAX_RECEIPT_AMOUNT = Decimal("999999999.9999")


class ReceiptStatus(StrEnum):
    DRAFT = "DRAFT"
    POSTED = "POSTED"
    REVERSED = "REVERSED"


@dataclass(frozen=True)
class ReceiptAllocation:
    id: str
    receipt_id: str
    invoice_id: str
    amount: Decimal

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValidationError("Allocation amount must be positive.")


@dataclass
class Receipt:
    id: str
    entity_id: str
    customer_id: str
    number: str
    receipt_date: date
    currency_code: str
    amount: Decimal
    creator_user_id: str
    cash_account_id: str
    status: ReceiptStatus
    reference: str | None = None
    advances_account_id: str | None = None
    allocations: list[ReceiptAllocation] = field(default_factory=list)
    journal_id: str | None = None
    engine_reference: str | None = None
    reversal_journal_id: str | None = None
    official_number: str | None = None

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValidationError("Receipt amount must be positive.")
        if self.amount > MAX_RECEIPT_AMOUNT:
            raise ValidationError("Receipt amount exceeds storable capacity.")

    def allocated_total(self) -> Decimal:
        return sum((a.amount for a in self.allocations), Decimal("0"))

    def unallocated_amount(self) -> Decimal:
        return self.amount - self.allocated_total()
