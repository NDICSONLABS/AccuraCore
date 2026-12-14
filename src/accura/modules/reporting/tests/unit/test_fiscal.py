from __future__ import annotations

from datetime import date

import pytest

from accura.modules.reporting.domain.errors import ReportConfigurationError
from accura.modules.reporting.domain.fiscal import (
    fiscal_year_containing,
    is_full_fiscal_year,
    prior_comparative,
)


def test_calendar_full_year_compares_to_prior_full_year() -> None:
    assert prior_comparative(date(2026, 1, 1), date(2026, 12, 31), 1, 1) == (
        date(2025, 1, 1),
        date(2025, 12, 31),
    )


def test_non_calendar_full_year_compares_to_prior_full_year() -> None:
    assert prior_comparative(date(2026, 7, 1), date(2027, 6, 30), 7, 1) == (
        date(2025, 7, 1),
        date(2026, 6, 30),
    )


def test_partial_range_shifts_by_one_calendar_year() -> None:
    assert prior_comparative(date(2026, 1, 1), date(2026, 3, 31), 1, 1) == (
        date(2025, 1, 1),
        date(2025, 3, 31),
    )


def test_partial_range_inside_non_calendar_fiscal_year() -> None:
    assert prior_comparative(date(2026, 10, 1), date(2026, 12, 31), 7, 1) == (
        date(2025, 10, 1),
        date(2025, 12, 31),
    )


def test_leap_full_year_compares_to_shorter_prior_year() -> None:
    prior_start, prior_end = prior_comparative(date(2024, 1, 1), date(2024, 12, 31), 1, 1)
    assert (prior_start, prior_end) == (date(2023, 1, 1), date(2023, 12, 31))
    assert (prior_end - prior_start).days == 364


def test_leap_day_in_partial_range_clamps_to_february_28() -> None:
    assert prior_comparative(date(2024, 2, 1), date(2024, 2, 29), 1, 1) == (
        date(2023, 2, 1),
        date(2023, 2, 28),
    )


def test_date_before_fiscal_start_belongs_to_previous_fiscal_year() -> None:
    bounds = fiscal_year_containing(date(2027, 6, 30), 7, 1)
    assert bounds.start == date(2026, 7, 1)
    assert bounds.end == date(2027, 6, 30)


def test_date_on_fiscal_start_belongs_to_that_fiscal_year() -> None:
    bounds = fiscal_year_containing(date(2026, 7, 1), 7, 1)
    assert bounds.start == date(2026, 7, 1)
    assert bounds.end == date(2027, 6, 30)


def test_february_29_start_clamps_in_non_leap_year() -> None:
    assert fiscal_year_containing(date(2025, 3, 1), 2, 29).start == date(2025, 2, 28)
    assert fiscal_year_containing(date(2024, 3, 1), 2, 29).start == date(2024, 2, 29)


def test_february_29_fiscal_year_comparative_is_contiguous() -> None:
    prior_start, prior_end = prior_comparative(date(2024, 2, 29), date(2025, 2, 27), 2, 29)
    assert prior_start == date(2023, 2, 28)
    assert prior_end == date(2024, 2, 28)


def test_full_fiscal_year_is_detected() -> None:
    assert is_full_fiscal_year(date(2026, 7, 1), date(2027, 6, 30), 7, 1) is True
    assert is_full_fiscal_year(date(2026, 7, 1), date(2027, 3, 31), 7, 1) is False


def test_invalid_month_is_rejected() -> None:
    with pytest.raises(ReportConfigurationError):
        prior_comparative(date(2026, 1, 1), date(2026, 12, 31), 13, 1)
    with pytest.raises(ReportConfigurationError):
        prior_comparative(date(2026, 1, 1), date(2026, 12, 31), 0, 1)


def test_invalid_day_is_rejected() -> None:
    with pytest.raises(ReportConfigurationError):
        prior_comparative(date(2026, 1, 1), date(2026, 12, 31), 4, 31)
    with pytest.raises(ReportConfigurationError):
        prior_comparative(date(2026, 1, 1), date(2026, 12, 31), 2, 30)


def test_reversed_range_is_rejected() -> None:
    with pytest.raises(ReportConfigurationError):
        prior_comparative(date(2026, 12, 31), date(2026, 1, 1), 1, 1)
