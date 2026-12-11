from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from accura.modules.reporting.domain.configuration import ResultPresentation
from accura.modules.reporting.domain.statements import (
    LineKind,
    StatementKind,
    StatementSide,
)


@dataclass(frozen=True)
class StatementLineResult:
    ref: str
    label: str
    kind: LineKind
    position: int
    side: StatementSide | None
    amount: Decimal
    gross: Decimal | None = None
    contra: Decimal | None = None


@dataclass(frozen=True)
class StatementControl:
    code: str
    label: str
    passed: bool
    left: Decimal
    right: Decimal


@dataclass(frozen=True)
class FinancialStatement:
    entity_id: str
    kind: StatementKind
    version: str
    currency_code: str
    start_date: date
    end_date: date
    result_presentation: ResultPresentation
    lines: list[StatementLineResult]
    controls: list[StatementControl]
    unmapped_codes: tuple[str, ...]
    generated_at: datetime
