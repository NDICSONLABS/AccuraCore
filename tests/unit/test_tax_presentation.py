from __future__ import annotations

from decimal import Decimal

import pytest

from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.tax_presentation import (
    DocumentTaxSummary,
    TaxedLine,
    TaxPresentation,
)

LINES = (
    TaxedLine("Service A", Decimal("100.00"), Decimal("19.25")),
    TaxedLine("Service B", Decimal("33.33"), Decimal("6.42")),
)


def test_totals_are_identical_in_both_modes() -> None:
    net = DocumentTaxSummary(TaxPresentation.NET_EXCLUSIVE, LINES)
    gross = DocumentTaxSummary(TaxPresentation.TAX_INCLUSIVE, LINES)
    assert net.net_total == gross.net_total == Decimal("133.33")
    assert net.tax_total == gross.tax_total == Decimal("25.67")
    assert net.gross_total == gross.gross_total == Decimal("159.00")


def test_net_exclusive_display_sums_to_net_total() -> None:
    summary = DocumentTaxSummary(TaxPresentation.NET_EXCLUSIVE, LINES)
    shown = summary.display()
    assert sum((line.amount for line in shown), Decimal("0")) == summary.net_total
    assert all(line.tax == original.tax for line, original in zip(shown, LINES, strict=True))


def test_tax_inclusive_display_sums_to_gross_total() -> None:
    summary = DocumentTaxSummary(TaxPresentation.TAX_INCLUSIVE, LINES)
    shown = summary.display()
    assert sum((line.amount for line in shown), Decimal("0")) == summary.gross_total
    assert all(line.gross == line.amount for line in shown)


def test_tax_and_gross_are_available_in_both_modes() -> None:
    for mode in TaxPresentation:
        summary = DocumentTaxSummary(mode, LINES)
        for shown, original in zip(summary.display(), LINES, strict=True):
            assert shown.tax == original.tax
            assert shown.gross == original.net + original.tax


def test_empty_document_totals_are_zero() -> None:
    summary = DocumentTaxSummary(TaxPresentation.NET_EXCLUSIVE, ())
    assert summary.net_total == Decimal("0")
    assert summary.tax_total == Decimal("0")
    assert summary.gross_total == Decimal("0")
    assert summary.display() == ()


def test_negative_or_non_finite_amounts_rejected() -> None:
    with pytest.raises(ValidationError):
        TaxedLine("bad", Decimal("-1"), Decimal("0"))
    with pytest.raises(ValidationError):
        TaxedLine("bad", Decimal("1"), Decimal("NaN"))
    with pytest.raises(ValidationError):
        TaxedLine("  ", Decimal("1"), Decimal("0"))
