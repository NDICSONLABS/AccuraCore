from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

MAX_LINE_AMOUNT = Decimal("999999999.9999")


class BillStatus(StrEnum):
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    POSTED = "POSTED"


@dataclass(frozen=True)
class BillLine:
    description: str
    amount: Decimal

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValidationError("Line description is required.")
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValidationError("Line amount must be positive.")
        if self.amount > MAX_LINE_AMOUNT:
            raise ValidationError("Line amount exceeds storable capacity.")


@dataclass
class Bill:
    id: str
    entity_id: str
    supplier_id: str
    number: str
    issue_date: date
    due_date: date
    currency_code: str
    status: BillStatus
    creator_user_id: str
    expense_account_id: str
    lines: list[BillLine] = field(default_factory=list)
    approved_by_user_id: str | None = None
    approved_at: datetime | None = None
    journal_id: str | None = None
    engine_reference: str | None = None
    official_number: str | None = None

    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), Decimal("0"))


@dataclass(frozen=True)
class PurchasingPostingConfig:
    entity_id: str
    payable_account_id: str
    prepayments_account_id: str | None = None
    unallocated_to_prepayments: bool = False
    payment_approval_required: bool = True


def validate_dates(issue_date: date, due_date: date) -> None:
    if due_date < issue_date:
        raise ValidationError("Due date must not precede issue date.")


def validate_lines(lines: list[BillLine]) -> None:
    if not lines:
        raise ValidationError("A bill requires at least one line.")
