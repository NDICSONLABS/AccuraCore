from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

_CURRENCY_RE = re.compile(r"[A-Z]{3}")


@dataclass(frozen=True)
class Money:
    """Immutable monetary value. Never accepts binary float or non-finite amounts."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Money.amount must be a Decimal (binary float is forbidden)")
        if not self.amount.is_finite():
            raise ValueError("Money.amount must be finite (NaN/Infinity rejected)")
        if not _CURRENCY_RE.fullmatch(self.currency):
            raise ValueError("currency must be a 3-letter uppercase ISO 4217 code")
