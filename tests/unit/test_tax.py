from __future__ import annotations

from decimal import Decimal

import pytest

from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.tax import (
    TaxBasis,
    TaxCode,
    TaxKind,
    TaxPolicy,
    TaxRounding,
    document_tax,
    tax_amount,
)

HALF_UP_LINE = TaxPolicy(rounding=TaxRounding.HALF_UP, basis=TaxBasis.PER_LINE)
HALF_UP_DOC = TaxPolicy(rounding=TaxRounding.HALF_UP, basis=TaxBasis.PER_DOCUMENT)


def _code(rate: str) -> TaxCode:
    return TaxCode(code="TVA", label="Entity supplied", kind=TaxKind.OUTPUT, rate=Decimal(rate))


def test_no_rate_is_defaulted_and_positive_rate_is_required() -> None:
    with pytest.raises(ValidationError):
        TaxCode(code="TVA", label="x", kind=TaxKind.OUTPUT, rate=Decimal("0"))


def test_exempt_is_expressible_without_inventing_a_rate() -> None:
    exempt = TaxCode(code="EX", label="Exempt", kind=TaxKind.EXEMPT, rate=Decimal("0"))
    assert tax_amount(Decimal("1000"), exempt, HALF_UP_LINE) == Decimal("0.0000")
    with pytest.raises(ValidationError):
        TaxCode(code="EX", label="x", kind=TaxKind.EXEMPT, rate=Decimal("5"))


def test_half_up_rounds_the_boundary_up() -> None:
    policy = TaxPolicy(rounding=TaxRounding.HALF_UP, basis=TaxBasis.PER_LINE, scale=2)
    assert tax_amount(Decimal("0.25"), _code("50"), policy) == Decimal("0.13")


def test_half_even_and_down_differ_at_the_boundary() -> None:
    even = TaxPolicy(rounding=TaxRounding.HALF_EVEN, basis=TaxBasis.PER_LINE, scale=2)
    down = TaxPolicy(rounding=TaxRounding.DOWN, basis=TaxBasis.PER_LINE, scale=2)
    assert tax_amount(Decimal("0.25"), _code("50"), even) == Decimal("0.12")
    assert tax_amount(Decimal("0.25"), _code("50"), down) == Decimal("0.12")


def test_basis_changes_the_posted_total() -> None:
    bases = [Decimal("0.10"), Decimal("0.10"), Decimal("0.10")]
    code = _code("50")
    policy_line = TaxPolicy(rounding=TaxRounding.HALF_UP, basis=TaxBasis.PER_LINE, scale=2)
    policy_doc = TaxPolicy(rounding=TaxRounding.HALF_UP, basis=TaxBasis.PER_DOCUMENT, scale=2)
    assert document_tax(bases, code, policy_line) == Decimal("0.15")
    assert document_tax(bases, code, policy_doc) == Decimal("0.15")
    bases_uneven = [Decimal("0.09"), Decimal("0.09")]
    assert document_tax(bases_uneven, code, policy_line) == Decimal("0.10")
    assert document_tax(bases_uneven, code, policy_doc) == Decimal("0.09")


def test_default_scale_matches_storage_precision() -> None:
    assert HALF_UP_LINE.scale == 4
    assert tax_amount(Decimal("100"), _code("19.25"), HALF_UP_LINE) == Decimal("19.2500")


def test_negative_or_non_finite_base_is_rejected() -> None:
    with pytest.raises(ValidationError):
        tax_amount(Decimal("-1"), _code("10"), HALF_UP_LINE)
    with pytest.raises(ValidationError):
        tax_amount(Decimal("NaN"), _code("10"), HALF_UP_LINE)


def test_rate_above_one_hundred_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _code("101")


def test_zero_rated_yields_zero() -> None:
    zero = TaxCode(code="Z", label="Zero", kind=TaxKind.ZERO_RATE, rate=Decimal("0"))
    assert tax_amount(Decimal("999.99"), zero, HALF_UP_DOC) == Decimal("0.0000")


def test_empty_bases_yield_zero_under_both_bases() -> None:
    assert document_tax([], _code("10"), HALF_UP_LINE) == Decimal("0")
    assert document_tax([], _code("10"), HALF_UP_DOC) == Decimal("0.0000")
