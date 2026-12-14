from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountType,
    build_accounting_use_cases,
)
from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import (
    OrganizationUseCases,
    build_organization_use_cases,
)
from accura.modules.reporting.domain.configuration import BilanPresentation
from accura.modules.reporting.domain.errors import ReportConfigurationError
from accura.modules.reporting.domain.statement_results import FinancialStatement
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import (
    ReportingUseCases,
    build_reporting_use_cases,
    install_sycebunol_definitions,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid


class _Currency:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _reporting(session: Session, org: OrganizationUseCases) -> ReportingUseCases:
    return build_reporting_use_cases(
        session,
        ReportingEntityDirectory(_Currency(org)),
        audit=RecordingAuditSink(SqlAlchemyAuditStore(session), None),
    )


def _seed(engine: Engine) -> dict[str, object]:
    """Seed two journals inside one calendar year.

    python-accounting maintains its own ReportingPeriod per calendar year, and
    creating an application period does not provision it. Every posting here
    therefore stays inside the year the engine already holds. Non-calendar
    fiscal derivation is exercised by passing fiscal_year_start to bilan(),
    which is a use-case parameter independent of entity provisioning.
    """
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"bc-{suffix}@example.com", "BC", "pw-1234567890")
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Currency(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        equity = accounting.accounts.create(entity.id, "101", "Dotation", AccountType.EQUITY)
        bank = accounting.accounts.create(entity.id, "521", "Banque", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Cotisations", AccountType.INCOME)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 12, 31)
        )
        accounting.periods.open(period.id)

        def post(ref: str, when: date, debit: str, credit: str, amount: str) -> None:
            journal = accounting.journals.create_draft(
                entity.id,
                f"{ref}-{suffix}",
                when,
                ref,
                [
                    {"account_id": debit, "debit": Decimal(amount), "credit": Decimal("0")},
                    {"account_id": credit, "debit": Decimal("0"), "credit": Decimal(amount)},
                ],
            )
            accounting.journals.post(s, journal.id, user.id)

        post("DOT", date(2026, 1, 10), bank.id, equity.id, "100")
        post("COT", date(2026, 7, 10), bank.id, income.id, "50")

        _reporting(s, org).configuration.set_result_presentation(entity.id, "COMPUTED_RESULT")
    return {"entity_id": entity.id, "org": org}


def _enable_comparative(engine: Engine, ids: dict[str, object]) -> None:
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        _reporting(s, org).configuration.set_bilan_presentation(
            str(ids["entity_id"]), BilanPresentation.COMPARATIVE
        )


def _bilan(
    engine: Engine,
    ids: dict[str, object],
    start: date,
    end: date,
    *,
    fiscal: tuple[int, int] | None = None,
) -> FinancialStatement:
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        return _reporting(s, org).statements.bilan(
            str(ids["entity_id"]), start, end, fiscal_year_start=fiscal
        )


def test_standard_is_default_and_has_no_comparative(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    report = _bilan(reporting_engine, ids, date(2026, 1, 1), date(2026, 12, 31))
    assert report.presentation is BilanPresentation.STANDARD
    assert report.comparative_start_date is None
    assert report.comparative_end_date is None
    assert report.comparative_controls == ()
    assert all(line.comparative_amount is None for line in report.lines)
    amounts = {line.ref: line.amount for line in report.lines}
    assert amounts["BW"] == Decimal("150")
    assert amounts["DZ"] == Decimal("150")


def test_comparative_requires_fiscal_settings(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    _enable_comparative(reporting_engine, ids)
    with pytest.raises(ReportConfigurationError):
        _bilan(reporting_engine, ids, date(2026, 1, 1), date(2026, 12, 31))


def test_comparative_derives_prior_calendar_year(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    _enable_comparative(reporting_engine, ids)
    report = _bilan(reporting_engine, ids, date(2026, 1, 1), date(2026, 12, 31), fiscal=(1, 1))
    assert report.presentation is BilanPresentation.COMPARATIVE
    assert report.comparative_start_date == date(2025, 1, 1)
    assert report.comparative_end_date == date(2025, 12, 31)

    current = {line.ref: line.amount for line in report.lines}
    prior = {line.ref: line.comparative_amount for line in report.lines}
    assert current["BW"] == Decimal("150")
    # No activity was posted in 2025, so the prior column is zero, not None.
    assert prior["BW"] == Decimal("0")
    assert prior["DZ"] == Decimal("0")

    assert len(report.comparative_controls) == 1
    assert report.comparative_controls[0].code == "BZ_DZ"
    assert report.comparative_controls[0].passed is True


def test_comparative_derives_non_calendar_fiscal_year(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    _enable_comparative(reporting_engine, ids)
    report = _bilan(reporting_engine, ids, date(2025, 7, 1), date(2026, 6, 30), fiscal=(7, 1))
    assert report.comparative_start_date == date(2024, 7, 1)
    assert report.comparative_end_date == date(2025, 6, 30)
    current = {line.ref: line.amount for line in report.lines}
    # Only the January 2026 dotation falls inside this fiscal range.
    assert current["BW"] == Decimal("100")


def test_breakdown_reconciles_in_both_columns(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    _enable_comparative(reporting_engine, ids)
    report = _bilan(reporting_engine, ids, date(2026, 1, 1), date(2026, 12, 31), fiscal=(1, 1))
    checked = 0
    for line in report.lines:
        if line.side is None or line.side.value != "ACTIF":
            continue
        if line.gross is not None and line.contra is not None:
            assert line.gross + line.contra == line.amount, line.ref
            checked += 1
        if (
            line.comparative_gross is not None
            and line.comparative_contra is not None
            and line.comparative_amount is not None
        ):
            assert line.comparative_gross + line.comparative_contra == line.comparative_amount, (
                line.ref
            )
    assert checked > 0
    for line in report.lines:
        if line.side is not None and line.side.value == "PASSIF":
            assert line.gross is None
            assert line.contra is None
            assert line.comparative_gross is None
            assert line.comparative_contra is None
