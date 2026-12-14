from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from accura.modules.reporting.domain.cash_flow import CashFlowMethod, CashFlowRule
from accura.modules.reporting.domain.configuration import (
    BilanPresentation,
    EntityReportConfig,
    ImpairmentApportionment,
    ResultPresentation,
)
from accura.modules.reporting.domain.statements import (
    AccountPattern,
    BalanceDirection,
    FormulaOp,
    LineFormula,
    LineKind,
    StatementDefinition,
    StatementKind,
    StatementLine,
    StatementSide,
)
from accura.modules.reporting.infrastructure.sqlalchemy.models import (
    EntityReportConfigModel,
    StatementDefinitionModel,
    StatementLineModel,
)
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


def _pattern_to_json(pattern: AccountPattern) -> dict[str, Any]:
    return {
        "prefix": pattern.prefix,
        "excludes": list(pattern.excludes),
        "direction": pattern.direction.value,
    }


def _pattern_from_json(raw: dict[str, Any]) -> AccountPattern:
    return AccountPattern(
        prefix=str(raw["prefix"]),
        excludes=tuple(str(e) for e in raw.get("excludes", [])),
        direction=BalanceDirection(str(raw.get("direction", "ANY"))),
    )


def _formula_to_json(formula: LineFormula) -> dict[str, Any]:
    return {"op": formula.op.value, "refs": list(formula.refs)}


def _formula_from_json(raw: dict[str, Any]) -> LineFormula:
    return LineFormula(
        op=FormulaOp(str(raw["op"])),
        refs=tuple(str(r) for r in raw["refs"]),
    )


class SqlAlchemyStatementDefinitionRepository:
    """Reporting-owned tables only; no accounting models are imported."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def _flush_guarded(self) -> None:
        try:
            self._s.flush()
        except IntegrityError as exc:
            raise ValidationError("That statement kind and version already exists.") from exc

    @staticmethod
    def _to_domain(m: StatementDefinitionModel) -> StatementDefinition:
        lines = tuple(
            StatementLine(
                ref=line.ref,
                label=line.label,
                kind=LineKind(line.kind),
                position=line.position,
                side=StatementSide(line.side) if line.side is not None else None,
                negative=line.negative,
                patterns=tuple(_pattern_from_json(p) for p in line.patterns),
                formula=(_formula_from_json(line.formula) if line.formula is not None else None),
            )
            for line in m.lines
        )
        return StatementDefinition(
            id=m.id,
            kind=StatementKind(m.kind),
            version=m.version,
            label=m.label,
            lines=lines,
        )

    def save(self, definition: StatementDefinition) -> None:
        m = self._s.get(StatementDefinitionModel, definition.id)
        if m is None:
            m = StatementDefinitionModel(id=definition.id)
            self._s.add(m)
        m.kind = definition.kind.value
        m.version = definition.version
        m.label = definition.label
        for existing in list(m.lines):
            self._s.delete(existing)
        self._flush_guarded()
        for line in definition.lines:
            self._s.add(
                StatementLineModel(
                    id=generate_uuid(),
                    definition_id=m.id,
                    ref=line.ref,
                    label=line.label,
                    kind=line.kind.value,
                    position=line.position,
                    side=line.side.value if line.side is not None else None,
                    negative=line.negative,
                    patterns=[_pattern_to_json(p) for p in line.patterns],
                    formula=(_formula_to_json(line.formula) if line.formula is not None else None),
                )
            )
        self._s.flush()

    def get(self, kind: StatementKind, version: str) -> StatementDefinition | None:
        stmt = sa.select(StatementDefinitionModel).where(
            StatementDefinitionModel.kind == kind.value,
            StatementDefinitionModel.version == version,
        )
        m = self._s.execute(stmt).scalar_one_or_none()
        return self._to_domain(m) if m is not None else None

    def list_definitions(self) -> Sequence[StatementDefinition]:
        stmt = sa.select(StatementDefinitionModel).order_by(
            StatementDefinitionModel.kind, StatementDefinitionModel.version
        )
        return [self._to_domain(m) for m in self._s.execute(stmt).scalars()]


class SqlAlchemyEntityReportConfigRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, config: EntityReportConfig) -> None:
        m = self._s.get(EntityReportConfigModel, config.entity_id)
        if m is None:
            m = EntityReportConfigModel(entity_id=config.entity_id)
            self._s.add(m)
        m.result_presentation = config.result_presentation.value
        m.cash_flow_method = config.cash_flow_method.value
        m.cash_account_prefixes = list(config.cash_account_prefixes)
        m.treasury_balance_prefixes = list(config.treasury_balance_prefixes)
        m.cash_flow_rules = [
            {
                "ref": rule.ref,
                "prefixes": list(rule.prefixes),
                "excludes": list(rule.excludes),
            }
            for rule in config.cash_flow_rules
        ]
        m.impairment_apportionment = config.impairment_apportionment.value
        m.bilan_presentation = config.bilan_presentation.value
        self._s.flush()

    def get(self, entity_id: str) -> EntityReportConfig | None:
        m = self._s.get(EntityReportConfigModel, entity_id)
        if m is None:
            return None
        return EntityReportConfig(
            entity_id=m.entity_id,
            result_presentation=ResultPresentation(m.result_presentation),
            cash_flow_method=CashFlowMethod(m.cash_flow_method),
            cash_account_prefixes=tuple(m.cash_account_prefixes),
            treasury_balance_prefixes=tuple(m.treasury_balance_prefixes),
            cash_flow_rules=tuple(
                CashFlowRule(
                    ref=str(raw["ref"]),
                    prefixes=tuple(str(p) for p in raw["prefixes"]),
                    excludes=tuple(str(e) for e in raw.get("excludes", [])),
                )
                for raw in m.cash_flow_rules
            ),
            impairment_apportionment=ImpairmentApportionment(m.impairment_apportionment),
            bilan_presentation=BilanPresentation(m.bilan_presentation),
        )
