from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from accura.modules.reporting.domain.errors import StatementDefinitionError

SYCEBUNOL_VERSION = "SYCEBUNOL-2026-11-r2"


class StatementKind(StrEnum):
    BILAN = "BILAN"
    COMPTE_RESULTAT = "COMPTE_RESULTAT"


class LineKind(StrEnum):
    HEADING = "HEADING"
    DETAIL = "DETAIL"
    TOTAL = "TOTAL"


class StatementSide(StrEnum):
    ACTIF = "ACTIF"
    PASSIF = "PASSIF"


class BalanceDirection(StrEnum):
    """Which balance of a matched account feeds the line.

    ANY takes the net balance. DEBIT/CREDIT take only that side, which is how the
    SYCEBUNOL table splits 41/419, 40/409 and 52/53 across actif and passif.
    """

    ANY = "ANY"
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class FormulaOp(StrEnum):
    SUM = "sum"
    DIFF = "diff"


@dataclass(frozen=True)
class AccountPattern:
    """Prefix match with prefix exclusions, e.g. 24 sauf 245 et 2495."""

    prefix: str
    excludes: tuple[str, ...] = ()
    direction: BalanceDirection = BalanceDirection.ANY

    def __post_init__(self) -> None:
        if not self.prefix.strip():
            raise StatementDefinitionError("An account pattern needs a prefix.")

    def matches(self, account_code: str) -> bool:
        if not account_code.startswith(self.prefix):
            return False
        return not any(account_code.startswith(e) for e in self.excludes)


@dataclass(frozen=True)
class LineFormula:
    op: FormulaOp
    refs: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.refs:
            raise StatementDefinitionError("A formula needs at least one reference.")
        if self.op is FormulaOp.DIFF and len(self.refs) != 2:
            raise StatementDefinitionError("A diff formula needs exactly two refs.")


@dataclass(frozen=True)
class StatementLine:
    ref: str
    label: str
    kind: LineKind
    position: int
    side: StatementSide | None = None
    negative: bool = False
    patterns: tuple[AccountPattern, ...] = ()
    formula: LineFormula | None = None


@dataclass(frozen=True)
class StatementDefinition:
    id: str
    kind: StatementKind
    version: str
    label: str
    lines: tuple[StatementLine, ...]


def validate_lines(lines: tuple[StatementLine, ...]) -> None:
    """Structural validation only. No accounting meaning is inferred here."""
    if not lines:
        raise StatementDefinitionError("A statement definition needs lines.")
    refs: set[str] = set()
    for line in lines:
        if not line.ref.strip() or not line.label.strip():
            raise StatementDefinitionError("Every line needs a ref and a label.")
        if line.ref in refs:
            raise StatementDefinitionError(f"Duplicate line ref '{line.ref}'.")
        refs.add(line.ref)
        if line.kind is LineKind.DETAIL:
            if not line.patterns:
                raise StatementDefinitionError(f"Detail line '{line.ref}' needs account patterns.")
            if line.formula is not None:
                raise StatementDefinitionError(
                    f"Detail line '{line.ref}' must not carry a formula."
                )
        else:
            if line.formula is None:
                raise StatementDefinitionError(
                    f"{line.kind.value} line '{line.ref}' needs a formula."
                )
            if line.patterns:
                raise StatementDefinitionError(
                    f"{line.kind.value} line '{line.ref}' must not carry patterns."
                )
    for line in lines:
        if line.formula is None:
            continue
        for ref in line.formula.refs:
            if ref not in refs:
                raise StatementDefinitionError(
                    f"Line '{line.ref}' references unknown line '{ref}'."
                )
            if ref == line.ref:
                raise StatementDefinitionError(f"Line '{line.ref}' cannot reference itself.")


def unmapped_codes(
    definition: StatementDefinition, account_codes: tuple[str, ...]
) -> tuple[str, ...]:
    """Codes matched by no DETAIL pattern, in input order.

    The caller supplies the account universe; this function does not decide which
    accounts belong on a statement.
    """
    patterns = [
        pattern
        for line in definition.lines
        if line.kind is LineKind.DETAIL
        for pattern in line.patterns
    ]
    return tuple(
        code for code in account_codes if not any(pattern.matches(code) for pattern in patterns)
    )
