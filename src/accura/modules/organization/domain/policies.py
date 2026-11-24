from __future__ import annotations

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from accura.shared_kernel.errors import ValidationError

_CURRENCY_RE = re.compile(r"[A-Z]{3}")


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


def validate_permission_pair(a: str, b: str, catalog: frozenset[str]) -> None:
    if a == b or a not in catalog or b not in catalog:
        raise ValidationError("Invalid separation-of-duties permission pair.")
