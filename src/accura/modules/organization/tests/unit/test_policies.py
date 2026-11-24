from __future__ import annotations

import pytest

from accura.modules.organization.domain.policies import (
    validate_currency,
    validate_fiscal_start,
    validate_permission_pair,
    validate_timezone,
)
from accura.shared_kernel.errors import ValidationError


def test_currency_uppercase_only() -> None:
    assert validate_currency("XAF") == "XAF"
    with pytest.raises(ValidationError):
        validate_currency("xaf")


def test_timezone_validated() -> None:
    assert validate_timezone("Africa/Douala") == "Africa/Douala"
    with pytest.raises(ValidationError):
        validate_timezone("Mars/Olympus")


def test_fiscal_start_bounds() -> None:
    validate_fiscal_start(1, 1)
    with pytest.raises(ValidationError):
        validate_fiscal_start(13, 1)


def test_sod_pair_must_differ_and_be_known() -> None:
    catalog = frozenset({"a.create", "a.approve"})
    validate_permission_pair("a.create", "a.approve", catalog)
    with pytest.raises(ValidationError):
        validate_permission_pair("a.create", "a.create", catalog)
    with pytest.raises(ValidationError):
        validate_permission_pair("a.create", "nope", catalog)
