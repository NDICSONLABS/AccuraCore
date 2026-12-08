from __future__ import annotations

from decimal import Decimal

from accura.modules.reporting.domain.apportionment import (
    impairment_apportionments,
    pro_rata_split,
)
from accura.modules.reporting.domain.reports import AccountSums, ReportAccount

ZERO = Decimal("0")


def _activity(code: str, net: str) -> AccountSums:
    amount = Decimal(net)
    return AccountSums(
        account=ReportAccount(
            account_id=code,
            account_code=code,
            account_name=code,
            account_type="ASSET",
        ),
        opening_debit=ZERO,
        opening_credit=ZERO,
        movement_debit=amount if amount > ZERO else ZERO,
        movement_credit=-amount if amount < ZERO else ZERO,
    )


def test_equal_weights_assign_residue_to_first() -> None:
    shares = pro_rata_split(
        Decimal("100"), {"A": Decimal("1"), "B": Decimal("1"), "C": Decimal("1")}
    )
    assert shares["A"] == Decimal("33.3334")
    assert shares["B"] == Decimal("33.3333")
    assert shares["C"] == Decimal("33.3333")
    assert sum(shares.values(), ZERO) == Decimal("100")


def test_negative_residual_splits_exactly() -> None:
    shares = pro_rata_split(Decimal("-100"), {"AE": Decimal("600"), "AF": Decimal("400")})
    assert shares["AE"] == Decimal("-60")
    assert shares["AF"] == Decimal("-40")
    assert sum(shares.values(), ZERO) == Decimal("-100")


def test_zero_weights_returns_empty() -> None:
    assert pro_rata_split(Decimal("100"), {"A": ZERO, "B": ZERO}) == {}


def test_zero_residual_returns_empty() -> None:
    assert pro_rata_split(ZERO, {"A": Decimal("1")}) == {}


def test_single_weight_takes_all() -> None:
    shares = pro_rata_split(Decimal("12.3456"), {"A": Decimal("9")})
    assert shares == {"A": Decimal("12.3456")}


def test_seven_way_split_sums_exactly() -> None:
    weights = {ref: Decimal("1") for ref in "ABCDEFG"}
    shares = pro_rata_split(Decimal("100"), weights)
    assert len(shares) == 7
    assert sum(shares.values(), ZERO) == Decimal("100")
    assert shares["A"] == Decimal("14.2858")
    assert shares["G"] == Decimal("14.2857")


def test_tie_break_is_deterministic() -> None:
    shares = pro_rata_split(Decimal("0.0001"), {"B": Decimal("500"), "A": Decimal("500")})
    assert shares["A"] == Decimal("0.0001")
    assert shares["B"] == Decimal("0.0000")


def test_uncoded_impairment_is_apportioned() -> None:
    sums = (
        _activity("2193", "600"),
        _activity("2198", "400"),
        _activity("291900", "-100"),
    )
    assert impairment_apportionments(sums) == {
        "AE": Decimal("-60"),
        "AF": Decimal("-40"),
    }


def test_coded_impairment_is_skipped() -> None:
    sums = (
        _activity("2193", "600"),
        _activity("2198", "400"),
        _activity("291930", "-60"),
        _activity("291980", "-40"),
    )
    assert impairment_apportionments(sums) == {}


def test_no_gross_weight_leaves_residual_unmapped() -> None:
    sums = (_activity("291900", "-100"),)
    assert impairment_apportionments(sums) == {}
