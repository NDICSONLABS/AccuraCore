from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from accura.modules.reporting.domain.reports import ZERO, AccountSums

SCALE = Decimal("0.0001")


@dataclass(frozen=True)
class ImpairmentSplit:
    """One in-progress impairment prefix and the lines that receive it."""

    source_prefix: str
    coded_prefixes: tuple[str, ...]
    weights: tuple[tuple[str, tuple[str, ...]], ...]


IMPAIRMENT_SPLITS: tuple[ImpairmentSplit, ...] = (
    ImpairmentSplit(
        source_prefix="2919",
        coded_prefixes=("29193", "29198"),
        weights=(("AE", ("2193",)), ("AF", ("2198",))),
    ),
    ImpairmentSplit(
        source_prefix="2939",
        coded_prefixes=("29391", "29392", "29393", "29396", "29394", "29395", "29398"),
        weights=(
            ("AJ", ("2391", "2392", "2393", "2396")),
            ("AK", ("2394", "2395", "2398")),
        ),
    ),
    ImpairmentSplit(
        source_prefix="2949",
        coded_prefixes=(
            "29491",
            "29492",
            "29493",
            "29494",
            "29496",
            "29497",
            "29498",
            "29495",
        ),
        weights=(
            ("AL", ("2491", "2492", "2493", "2494", "2496", "2497", "2498")),
            ("AM", ("2495",)),
        ),
    ),
)


def _closing_net(item: AccountSums) -> Decimal:
    return item.opening_debit - item.opening_credit + item.movement_debit - item.movement_credit


def pro_rata_split(residual: Decimal, weights: dict[str, Decimal]) -> dict[str, Decimal]:
    """Split residual by absolute weight. Shares sum exactly to residual.

    Every share but the largest is truncated toward zero at the storage scale;
    the largest weight absorbs the residue, so no cent is created or lost.
    """
    total = sum((abs(weight) for weight in weights.values()), ZERO)
    if total == ZERO or residual == ZERO:
        return {}
    ordered = sorted(weights.items(), key=lambda kv: (-abs(kv[1]), kv[0]))
    shares: dict[str, Decimal] = {}
    allocated = ZERO
    for ref, weight in ordered[1:]:
        share = (residual * abs(weight) / total).quantize(SCALE, rounding=ROUND_DOWN)
        shares[ref] = share
        allocated += share
    shares[ordered[0][0]] = residual - allocated
    return shares


def impairment_apportionments(
    sums: Sequence[AccountSums],
    splits: tuple[ImpairmentSplit, ...] = IMPAIRMENT_SPLITS,
) -> dict[str, Decimal]:
    """Distribute uncoded in-progress impairment balances across Bilan lines."""
    out: dict[str, Decimal] = {}
    for split in splits:
        residual = ZERO
        for item in sums:
            code = item.account.account_code
            if not code.startswith(split.source_prefix):
                continue
            if any(code.startswith(prefix) for prefix in split.coded_prefixes):
                continue
            residual += _closing_net(item)
        if residual == ZERO:
            continue
        weights: dict[str, Decimal] = {}
        for ref, prefixes in split.weights:
            weight = ZERO
            for item in sums:
                if any(item.account.account_code.startswith(prefix) for prefix in prefixes):
                    weight += _closing_net(item)
            weights[ref] = weight
        for ref, share in pro_rata_split(residual, weights).items():
            out[ref] = out.get(ref, ZERO) + share
    return out


def apportioned_prefixes(
    splits: tuple[ImpairmentSplit, ...] = IMPAIRMENT_SPLITS,
) -> tuple[str, ...]:
    return tuple(split.source_prefix for split in splits)
