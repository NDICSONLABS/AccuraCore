from __future__ import annotations

import pytest
from sqlalchemy import Engine

from accura.modules.reporting.application.manage_statement_mapping import (
    ManageStatementMapping,
)
from accura.modules.reporting.domain.errors import StatementDefinitionError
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
from accura.modules.reporting.infrastructure.sqlalchemy.repositories import (
    SqlAlchemyStatementDefinitionRepository,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.shared_kernel.ids import generate_uuid


def _definition(version: str) -> StatementDefinition:
    return StatementDefinition(
        id=generate_uuid(),
        kind=StatementKind.BILAN,
        version=version,
        label="Test bilan",
        lines=(
            StatementLine(
                ref="AD",
                label="IMMOBILISATIONS INCORPORELLES",
                kind=LineKind.HEADING,
                position=1,
                side=StatementSide.ACTIF,
                formula=LineFormula(op=FormulaOp.SUM, refs=("AE",)),
            ),
            StatementLine(
                ref="AE",
                label="Brevets, licences, logiciels",
                kind=LineKind.DETAIL,
                position=2,
                side=StatementSide.ACTIF,
                patterns=(AccountPattern(prefix="21"),),
            ),
            StatementLine(
                ref="AL",
                label="Matériel, mobilier",
                kind=LineKind.DETAIL,
                position=3,
                side=StatementSide.ACTIF,
                patterns=(AccountPattern(prefix="24", excludes=("245", "2495")),),
            ),
            StatementLine(
                ref="BW",
                label="Banques et caisses",
                kind=LineKind.DETAIL,
                position=4,
                side=StatementSide.ACTIF,
                patterns=(AccountPattern(prefix="52", direction=BalanceDirection.DEBIT),),
            ),
            StatementLine(
                ref="AZ",
                label="TOTAL ACTIF IMMOBILISE",
                kind=LineKind.TOTAL,
                position=5,
                side=StatementSide.ACTIF,
                formula=LineFormula(op=FormulaOp.SUM, refs=("AD", "AE", "AL")),
            ),
        ),
    )


def _mapping(engine: Engine, session: object) -> ManageStatementMapping:
    from sqlalchemy.orm import Session

    assert isinstance(session, Session)
    return ManageStatementMapping(SqlAlchemyStatementDefinitionRepository(session))


def test_install_and_round_trip(reporting_engine: Engine) -> None:
    factory = build_session_factory(reporting_engine)
    version = f"v-{generate_uuid()[:8]}"
    with session_scope(factory) as s:
        mapping = _mapping(reporting_engine, s)
        installed = mapping.install(_definition(version))
        assert installed.id

    with session_scope(factory) as s:
        mapping = _mapping(reporting_engine, s)
        loaded = mapping.get(StatementKind.BILAN, version)
        assert loaded is not None
        assert [line.ref for line in loaded.lines] == ["AD", "AE", "AL", "BW", "AZ"]
        al = next(line for line in loaded.lines if line.ref == "AL")
        assert al.patterns[0].excludes == ("245", "2495")
        bw = next(line for line in loaded.lines if line.ref == "BW")
        assert bw.patterns[0].direction is BalanceDirection.DEBIT


def test_version_is_immutable(reporting_engine: Engine) -> None:
    factory = build_session_factory(reporting_engine)
    version = f"v-{generate_uuid()[:8]}"
    with session_scope(factory) as s:
        _mapping(reporting_engine, s).install(_definition(version))
    with pytest.raises(StatementDefinitionError), session_scope(factory) as s:
        _mapping(reporting_engine, s).install(_definition(version))


def test_unknown_formula_ref_rejected(reporting_engine: Engine) -> None:
    bad = StatementDefinition(
        id=generate_uuid(),
        kind=StatementKind.BILAN,
        version=f"v-{generate_uuid()[:8]}",
        label="Bad",
        lines=(
            StatementLine(
                ref="AZ",
                label="Total",
                kind=LineKind.TOTAL,
                position=1,
                formula=LineFormula(op=FormulaOp.SUM, refs=("NOPE",)),
            ),
        ),
    )
    factory = build_session_factory(reporting_engine)
    with pytest.raises(StatementDefinitionError), session_scope(factory) as s:
        _mapping(reporting_engine, s).install(bad)


def test_prefix_exclusions_and_unmapped(reporting_engine: Engine) -> None:
    factory = build_session_factory(reporting_engine)
    version = f"v-{generate_uuid()[:8]}"
    with session_scope(factory) as s:
        mapping = _mapping(reporting_engine, s)
        mapping.install(_definition(version))
        codes = ("2121", "2441", "2451", "24951", "5211", "6011")
        assert mapping.unmapped_accounts(StatementKind.BILAN, version, codes) == (
            "2451",
            "24951",
            "6011",
        )
