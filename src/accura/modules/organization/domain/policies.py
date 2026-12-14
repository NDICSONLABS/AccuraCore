from __future__ import annotations

import re
from calendar import monthrange
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from accura.shared_kernel.errors import ValidationError

_CURRENCY_RE = re.compile(r"[A-Z]{3}")

# A leap year is used so February permits 29. A 29 February fiscal start is
# valid configuration; the reporting fiscal resolver clamps it to 28 February
# in non-leap years. Days that never exist in a month are rejected here rather
# than repaired later.
_LEAP_REFERENCE_YEAR = 2000


def validate_currency(code: str) -> str:
    if not _CURRENCY_RE.fullmatch(code):
        raise ValidationError("currency_code must be a 3-letter uppercase ISO code.")
    return code


def validate_timezone(tz: str) -> str:
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError("Unknown timezone.") from exc
    return tz


def validate_fiscal_start(month: int, day: int) -> None:
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValidationError("Invalid fiscal year start month/day.")
    if day > monthrange(_LEAP_REFERENCE_YEAR, month)[1]:
        raise ValidationError("Invalid fiscal year start day for that month.")


def validate_permission_pair(a: str, b: str, catalog: frozenset[str]) -> None:
    if a == b or a not in catalog or b not in catalog:
        raise ValidationError("Invalid separation-of-duties permission pair.")
