from __future__ import annotations

from datetime import date

from accura.modules.reporting.domain.fiscal import (
    fiscal_year_containing,
    prior_comparative,
)


def test_day_before_mid_month_start_belongs_to_prior_fiscal_year() -> None:
    bounds = fiscal_year_containing(date(2026, 7, 10), 7, 15)
    assert bounds.start == date(2025, 7, 15)
    assert bounds.end == date(2026, 7, 14)


def test_day_on_mid_month_start_belongs_to_new_fiscal_year() -> None:
    bounds = fiscal_year_containing(date(2026, 7, 15), 7, 15)
    assert bounds.start == date(2026, 7, 15)
    assert bounds.end == date(2027, 7, 14)


def test_full_mid_month_fiscal_year_compares_to_prior_full_year() -> None:
    assert prior_comparative(date(2026, 7, 15), date(2027, 7, 14), 7, 15) == (
        date(2025, 7, 15),
        date(2026, 7, 14),
    )


def test_partial_range_crossing_mid_month_start_shifts_by_calendar_year() -> None:
    assert prior_comparative(date(2026, 7, 10), date(2026, 7, 20), 7, 15) == (
        date(2025, 7, 10),
        date(2025, 7, 20),
    )
