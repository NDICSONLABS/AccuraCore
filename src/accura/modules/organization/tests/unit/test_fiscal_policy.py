from __future__ import annotations

import pytest

from accura.modules.organization.domain.policies import validate_fiscal_start
from accura.shared_kernel.errors import ValidationError


def test_ordinary_fiscal_starts_are_accepted() -> None:
    validate_fiscal_start(1, 1)
    validate_fiscal_start(7, 1)
    validate_fiscal_start(12, 31)
    validate_fiscal_start(4, 30)


def test_february_29_is_valid_configuration() -> None:
    """A leap-day fiscal start is permitted and clamped by the fiscal resolver."""
    validate_fiscal_start(2, 29)


def test_month_outside_calendar_is_rejected() -> None:
    for month in (0, 13, -1):
        with pytest.raises(ValidationError):
            validate_fiscal_start(month, 1)


def test_day_outside_range_is_rejected() -> None:
    for day in (0, 32, -1):
        with pytest.raises(ValidationError):
            validate_fiscal_start(1, day)


def test_days_that_never_exist_in_a_month_are_rejected() -> None:
    """These passed the range check but are impossible calendar dates.

    Accepting them persisted an entity whose comparative statement could never
    be generated.
    """
    for month, day in ((2, 30), (2, 31), (4, 31), (6, 31), (9, 31), (11, 31)):
        with pytest.raises(ValidationError):
            validate_fiscal_start(month, day)
