from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

ZERO = Decimal("0")


class TaxPresentation(StrEnum):
    """How a document displays amounts. Never changes the underlying arithmetic.

    NET_EXCLUSIVE: line amounts are net; tax shown separately; gross total shown.
    TAX_INCLUSIVE: line amounts are tax-inclusive; the tax portion and gross are
        itemised in the tax summary.
    """

    NET_EXCLUSIVE = "NET_EXCLUSIVE"
    TAX_INCLUSIVE = "TAX_INCLUSIVE"


@dataclass(frozen=True)
class TaxedLine:
    description: str
    net: Decimal
    tax: Decimal

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValidationError("A line description is required.")
        if not self.net.is_finite() or self.net < ZERO:
            raise ValidationError("Line net must be a non-negative finite amount.")
        if not self.tax.is_finite() or self.tax < ZERO:
            raise ValidationError("Line tax must be a non-negative finite amount.")

    @property
    def gross(self) -> Decimal:
        return self.net + self.tax


@dataclass(frozen=True)
class DisplayedLine:
    description: str
    amount: Decimal
    tax: Decimal
    gross: Decimal


@dataclass(frozen=True)
class DocumentTaxSummary:
    """Totals are computed once and are independent of presentation mode."""

    presentation: TaxPresentation
    lines: tuple[TaxedLine, ...]

    @property
    def net_total(self) -> Decimal:
        return sum((line.net for line in self.lines), ZERO)

    @property
    def tax_total(self) -> Decimal:
        return sum((line.tax for line in self.lines), ZERO)

    @property
    def gross_total(self) -> Decimal:
        return self.net_total + self.tax_total

    def display(self) -> tuple[DisplayedLine, ...]:
        inclusive = self.presentation is TaxPresentation.TAX_INCLUSIVE
        return tuple(
            DisplayedLine(
                description=line.description,
                amount=line.gross if inclusive else line.net,
                tax=line.tax,
                gross=line.gross,
            )
            for line in self.lines
        )
