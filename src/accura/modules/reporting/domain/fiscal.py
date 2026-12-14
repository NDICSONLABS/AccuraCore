from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from accura.modules.reporting.domain.errors import ReportConfigurationError

_MAX_DAY_IN_MONTH = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


@dataclass(frozen=True)
class FiscalYear:
    start: date
    end: date


def _fiscal_start(year: int, month: int, day: int) -> date:
    """Resolve a fiscal-year start date in a given calendar year.

    A 29 February start is permitted by entity configuration but does not exist
    in every year. In a non-leap year it is clamped to 28 February, which keeps
    the fiscal year anchored to the end of February rather than shifting it into
    March. This is a documented convention, not a statutory rule.
    """
    if month < 1 or month > 12:
        raise ReportConfigurationError("Fiscal-year start month must be between 1 and 12.")
    if day < 1 or day > _MAX_DAY_IN_MONTH[month - 1]:
        raise ReportConfigurationError(
            f"Fiscal-year start day {day} is not valid for month {month}."
        )
    if month == 2 and day == 29:
        try:
            return date(year, 2, 29)
        except ValueError:
            return date(year, 2, 28)
    return date(year, month, day)


def fiscal_year_containing(on_date: date, month: int, day: int) -> FiscalYear:
    """The fiscal year that contains `on_date`, from entity settings."""
    this_year = _fiscal_start(on_date.year, month, day)
    start = this_year if on_date >= this_year else _fiscal_start(on_date.year - 1, month, day)
    following = _fiscal_start(start.year + 1, month, day)
    return FiscalYear(start=start, end=following - timedelta(days=1))


def is_full_fiscal_year(start: date, end: date, month: int, day: int) -> bool:
    bounds = fiscal_year_containing(end, month, day)
    return start == bounds.start and end == bounds.end


def _shift_one_year_back(value: date) -> date:
    try:
        return value.replace(year=value.year - 1)
    except ValueError:
        return value.replace(year=value.year - 1, day=28)


def prior_comparative(start: date, end: date, month: int, day: int) -> tuple[date, date]:
    """Prior period for a comparative statement.

    Rule, stated explicitly:
      * A full fiscal year compares to the FULL prior fiscal year, derived from
        the entity's fiscal-year settings. This matches the SYCEBUNOL layouts,
        which present exercice N against exercice N-1.
      * Any other range compares to the same calendar range one year earlier.
        29 February clamps to 28 February when the prior year has no such day.

    A leap year therefore compares to a period one day shorter. That difference
    is inherent to comparing a leap year with a non-leap year and is reported
    rather than silently padded.
    """
    if end < start:
        raise ReportConfigurationError("Period end must not precede period start.")
    bounds = fiscal_year_containing(end, month, day)
    if start == bounds.start and end == bounds.end:
        prior_start = _fiscal_start(bounds.start.year - 1, month, day)
        return prior_start, bounds.start - timedelta(days=1)
    return _shift_one_year_back(start), _shift_one_year_back(end)
