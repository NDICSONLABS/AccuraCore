from datetime import date

from accura.modules.reporting.domain.fiscal import fiscal_year_containing, prior_comparative


def test_single_day_leap_period_clamps_to_february_28() -> None:
    assert prior_comparative(date(2024, 2, 29), date(2024, 2, 29), 1, 1) == (
        date(2023, 2, 28),
        date(2023, 2, 28),
    )


def test_fiscal_year_starting_december_31() -> None:
    bounds = fiscal_year_containing(date(2026, 12, 31), 12, 31)
    assert bounds.start == date(2026, 12, 31)
    assert bounds.end == date(2027, 12, 30)


def test_prior_of_full_fiscal_year_starting_december_31() -> None:
    assert prior_comparative(date(2026, 12, 31), date(2027, 12, 30), 12, 31) == (
        date(2025, 12, 31),
        date(2026, 12, 30),
    )


def test_day_before_fiscal_start_belongs_to_prior_fiscal_year() -> None:
    bounds = fiscal_year_containing(date(2026, 6, 30), 7, 1)
    assert bounds.start == date(2025, 7, 1)
    assert bounds.end == date(2026, 6, 30)


def test_mid_month_fiscal_start_uses_full_date_not_month() -> None:
    """Our resolution is day-sensitive; the engine's date_year is month-only.

    Pinned deliberately so the divergence is visible rather than implicit.
    """
    before = fiscal_year_containing(date(2026, 7, 10), 7, 15)
    assert before.start == date(2025, 7, 15)
    assert before.end == date(2026, 7, 14)


def test_date_on_mid_month_fiscal_start_belongs_to_that_year() -> None:
    bounds = fiscal_year_containing(date(2026, 7, 15), 7, 15)
    assert bounds.start == date(2026, 7, 15)
    assert bounds.end == date(2027, 7, 14)
