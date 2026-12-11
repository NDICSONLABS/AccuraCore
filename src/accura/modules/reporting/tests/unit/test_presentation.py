from __future__ import annotations

from decimal import Decimal

from accura.modules.reporting.domain.presentation import gross_and_contra, is_contra
from accura.modules.reporting.domain.reports import AccountSums, ReportAccount
from accura.modules.reporting.domain.statements import (
    AccountPattern,
    BalanceDirection,
    LineKind,
    StatementLine,
    StatementSide,
)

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


def _line(patterns: tuple[AccountPattern, ...]) -> StatementLine:
    return StatementLine(
        ref="AE",
        label="Test",
        kind=LineKind.DETAIL,
        position=1,
        side=StatementSide.ACTIF,
        patterns=patterns,
    )


def test_contra_prefixes_cover_all_asset_impairment_classes() -> None:
    for code in ("2812", "291930", "391", "491", "592"):
        assert is_contra(code), code
    for code in ("212", "2193", "251", "5211", "411"):
        assert not is_contra(code), code


def test_gross_and_contra_sum_to_net() -> None:
    line = _line((AccountPattern(prefix="212"), AccountPattern(prefix="2812")))
    gross, contra = gross_and_contra(line, (_activity("212", "200"), _activity("2812", "-100")))
    assert gross == Decimal("200")
    assert contra == Decimal("-100")
    assert gross + contra == Decimal("100")


def test_direction_filter_applies_to_the_breakdown() -> None:
    line = _line(
        (
            AccountPattern(prefix="52", direction=BalanceDirection.DEBIT),
            AccountPattern(prefix="592"),
        )
    )
    gross, contra = gross_and_contra(
        line,
        (
            _activity("5211", "1000"),
            _activity("5221", "-50"),
            _activity("5921", "-20"),
        ),
    )
    assert gross == Decimal("1000")
    assert contra == Decimal("-20")
    assert gross + contra == Decimal("980")
