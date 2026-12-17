from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountType,
    build_accounting_use_cases,
    ensure_reporting_period,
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
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"bcn-{suffix}@example.com", "BCN", "pw-1234567890")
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

        prior_period = accounting.periods.create(
            entity.id, f"P-2025-{suffix}", date(2025, 1, 1), date(2025, 12, 31)
        )
        current_period = accounting.periods.create(
            entity.id, f"P-2026-{suffix}", date(2026, 1, 1), date(2026, 12, 31)
        )
        accounting.periods.open(prior_period.id)
        accounting.periods.open(current_period.id)

        # The library provisions the current year through its own listener, not
        # arbitrary prior years. ADJUSTING accepts JournalEntry transactions;
        # LineItem.validate performs no period check, so compound journals pass.
        ensure_reporting_period(s, entity.id, 2025, adjusting=True)
        ensure_reporting_period(s, entity.id, 2026, adjusting=False)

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

        post("DOT", date(2025, 1, 10), bank.id, equity.id, "100")
        accounting.periods.close(prior_period.id)
        post("COT", date(2026, 1, 10), bank.id, income.id, "50")

        reporting = _reporting(s, org)
        reporting.configuration.set_result_presentation(entity.id, "COMPUTED_RESULT")
        reporting.configuration.set_bilan_presentation(entity.id, "COMPARATIVE")
    return {"entity_id": entity.id, "org": org}


def test_comparative_reports_nonzero_prior_year(reporting_engine: Engine) -> None:
    ids = _seed(reporting_engine)
    org = ids["org"]
    assert isinstance(org, OrganizationUseCases)
    factory = build_session_factory(reporting_engine)
    with session_scope(factory) as s:
        report = _reporting(s, org).statements.bilan(
            str(ids["entity_id"]),
            date(2026, 1, 1),
            date(2026, 12, 31),
            fiscal_year_start=(1, 1),
        )

    assert report.comparative_start_date == date(2025, 1, 1)
    assert report.comparative_end_date == date(2025, 12, 31)

    current = {line.ref: line.amount for line in report.lines}
    prior = {line.ref: line.comparative_amount for line in report.lines}
    assert current["BW"] == Decimal("150")
    assert prior["BW"] == Decimal("100")
    assert current["DZ"] == Decimal("150")
    assert prior["DZ"] == Decimal("100")

    assert len(report.comparative_controls) == 1
    assert report.comparative_controls[0].code == "BZ_DZ"
    assert report.comparative_controls[0].passed is True

    for line in report.lines:
        if line.side is not None and line.side.value == "ACTIF":
            if line.gross is not None and line.contra is not None:
                assert line.gross + line.contra == line.amount, line.ref
            if (
                line.comparative_gross is not None
                and line.comparative_contra is not None
                and line.comparative_amount is not None
            ):
                assert (
                    line.comparative_gross + line.comparative_contra == line.comparative_amount
                ), line.ref
        if line.side is not None and line.side.value == "PASSIF":
            assert line.comparative_gross is None
            assert line.comparative_contra is None
