from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from enum import StrEnum

from accura.shared_kernel.errors import ValidationError

ZERO = Decimal("0")
HUNDRED = Decimal("100")
MAX_RATE = Decimal("100")


class TaxKind(StrEnum):
    OUTPUT = "OUTPUT"
    INPUT = "INPUT"
    EXEMPT = "EXEMPT"
    ZERO_RATE = "ZERO_RATE"


class TaxRounding(StrEnum):
    HALF_UP = "HALF_UP"
    HALF_EVEN = "HALF_EVEN"
    DOWN = "DOWN"


class TaxBasis(StrEnum):
    PER_LINE = "PER_LINE"
    PER_DOCUMENT = "PER_DOCUMENT"


_ROUNDING = {
    TaxRounding.HALF_UP: ROUND_HALF_UP,
    TaxRounding.HALF_EVEN: ROUND_HALF_EVEN,
    TaxRounding.DOWN: ROUND_DOWN,
}


@dataclass(frozen=True)
class TaxCode:
    """An entity-supplied tax code. No rate is ever defaulted.

    EXEMPT and ZERO_RATE must carry a zero rate; OUTPUT and INPUT must carry a
    positive rate. This makes 'no tax' expressible without inventing a percentage.
    """

    code: str
    label: str
    kind: TaxKind
    rate: Decimal

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValidationError("A tax code is required.")
        if not self.label.strip():
            raise ValidationError("A tax label is required.")
        if not self.rate.is_finite() or self.rate < ZERO or self.rate > MAX_RATE:
            raise ValidationError("Tax rate must be between 0 and 100.")
        if self.kind in (TaxKind.EXEMPT, TaxKind.ZERO_RATE) and self.rate != ZERO:
            raise ValidationError("An exempt or zero-rated code must have rate 0.")
        if self.kind in (TaxKind.OUTPUT, TaxKind.INPUT) and self.rate <= ZERO:
            raise ValidationError("An output or input tax code requires a positive rate.")


@dataclass(frozen=True)
class TaxPolicy:
    """Explicit rounding choices. Neither is defaulted (D-08a, D-08b)."""

    rounding: TaxRounding
    basis: TaxBasis
    scale: int = 4

    def __post_init__(self) -> None:
        if self.scale < 0 or self.scale > 6:
            raise ValidationError("Tax scale must be between 0 and 6.")

    @property
    def quantum(self) -> Decimal:
        return Decimal(1).scaleb(-self.scale)


def _round(amount: Decimal, policy: TaxPolicy) -> Decimal:
    return amount.quantize(policy.quantum, rounding=_ROUNDING[policy.rounding])


def tax_amount(base: Decimal, code: TaxCode, policy: TaxPolicy) -> Decimal:
    """Tax on one net base. Exempt and zero-rated codes yield exactly zero."""
    if not base.is_finite() or base < ZERO:
        raise ValidationError("Tax base must be a non-negative finite amount.")
    if code.kind in (TaxKind.EXEMPT, TaxKind.ZERO_RATE):
        return _round(ZERO, policy)
    return _round(base * code.rate / HUNDRED, policy)


def document_tax(bases: Sequence[Decimal], code: TaxCode, policy: TaxPolicy) -> Decimal:
    """Total tax under the configured basis.

    PER_LINE rounds each base then sums; PER_DOCUMENT sums bases then rounds once.
    The two can differ by a cent, which is why the basis is explicit configuration.
    """
    if policy.basis is TaxBasis.PER_LINE:
        return sum((tax_amount(base, code, policy) for base in bases), ZERO)
    total_base = sum(bases, ZERO)
    return tax_amount(total_base, code, policy)
