from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

MAX_LINE_AMOUNT = Decimal("999999999.9999")


class DebitNoteStatus(StrEnum):
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    POSTED = "POSTED"
    REVERSED = "REVERSED"


@dataclass(frozen=True)
class DebitNoteLine:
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
class DebitNote:
    id: str
    entity_id: str
    supplier_id: str
    number: str
    issue_date: date
    currency_code: str
    status: DebitNoteStatus
    creator_user_id: str
    returns_account_id: str
    bill_id: str | None = None
    lines: list[DebitNoteLine] = field(default_factory=list)
    approved_by_user_id: str | None = None
    approved_at: datetime | None = None
    journal_id: str | None = None
    engine_reference: str | None = None
    reversal_journal_id: str | None = None
    official_number: str | None = None

    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), Decimal("0"))


def validate_debit_lines(lines: list[DebitNoteLine]) -> None:
    if not lines:
        raise ValidationError("A debit note requires at least one line.")
