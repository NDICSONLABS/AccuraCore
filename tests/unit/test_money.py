from __future__ import annotations

from decimal import Decimal

import pytest

from accura.shared_kernel.money import Money


def test_valid_money() -> None:
    m = Money(Decimal("100.00"), "XAF")
    assert m.amount == Decimal("100.00")
    assert m.currency == "XAF"


def test_rejects_float() -> None:
    with pytest.raises(TypeError):
        Money(12.5, "XAF")  # type: ignore[arg-type]


def test_rejects_nan() -> None:
    with pytest.raises(ValueError):
        Money(Decimal("NaN"), "XAF")


def test_rejects_lowercase_currency() -> None:
    with pytest.raises(ValueError):
        Money(Decimal("1"), "xaf")


def test_rejects_non_ascii_currency() -> None:
    with pytest.raises(ValueError):
        Money(Decimal("1"), "ＸＡＦ")
