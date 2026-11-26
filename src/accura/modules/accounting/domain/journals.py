from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class JournalStatus(StrEnum):
    DRAFT = "DRAFT"
    POSTED = "POSTED"


@dataclass(frozen=True)
class JournalLine:
    account_id: str
    debit: Decimal
    credit: Decimal

    def __post_init__(self) -> None:
        if self.debit < 0 or self.credit < 0:
            raise ValueError("Line amounts must be non-negative.")
        if self.debit > 0 and self.credit > 0:
            raise ValueError("A line cannot have both debit and credit.")


@dataclass
class Journal:
    id: str
    entity_id: str
    reference: str
    date: date
    narration: str
    status: JournalStatus
    lines: list[JournalLine] = field(default_factory=list)
    engine_reference: str | None = None
    reverses_id: str | None = None

    def total_debits(self) -> Decimal:
        return sum((line.debit for line in self.lines), Decimal("0"))

    def total_credits(self) -> Decimal:
        return sum((line.credit for line in self.lines), Decimal("0"))

    def is_balanced(self) -> Decimal:
        return self.total_debits()

    def balanced(self) -> bool:
        return self.total_debits() == self.total_credits() and self.total_debits() > 0
