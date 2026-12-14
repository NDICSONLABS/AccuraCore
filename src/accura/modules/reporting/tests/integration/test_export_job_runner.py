from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountType,
    build_accounting_use_cases,
    ensure_engine_schema,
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
from accura.modules.reporting.domain.export_jobs import ExportJobStatus
from accura.modules.reporting.domain.exports import ExportKind
from accura.modules.reporting.infrastructure.export_runner import drain
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_repository import (
    SqlAlchemyExportJobRepository,
)
from accura.modules.reporting.public import (
    OrganizationEntityDirectory as ReportingEntityDirectory,
)
from accura.modules.reporting.public import ReportingUseCases, build_reporting_use_cases
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid


@pytest.fixture(scope="module")
def runner_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("export runner tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


class _Currency:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _services(session: Session) -> ReportingUseCases:
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    return build_reporting_use_cases(
        session,
        ReportingEntityDirectory(_Currency(org)),
        audit=RecordingAuditSink(SqlAlchemyAuditStore(session), None),
    )


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"rn-{suffix}@example.com", "RN", "pw-1234567890")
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
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Rev", AccountType.INCOME)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)
        journal = accounting.journals.create_draft(
            entity.id,
            f"J-{suffix}",
            date(2026, 1, 10),
            "seed",
            [
                {"account_id": bank.id, "debit": Decimal("100"), "credit": Decimal("0")},
                {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal("100")},
            ],
        )
        accounting.journals.post(s, journal.id, user.id)
    return {"entity_id": entity.id, "user_id": user.id, "bank_id": bank.id}


def test_drain_completes_a_pending_job(runner_engine: Engine) -> None:
    ids = _seed(runner_engine)
    factory = build_session_factory(runner_engine)
    with session_scope(factory) as s:
        job = _services(s).export_jobs.enqueue(
            ids["entity_id"],
            ExportKind.TRIAL_BALANCE,
            {"start_date": "2026-01-01", "end_date": "2026-01-31"},
            ids["user_id"],
        )
        job_id = job.id

    assert drain(factory, limit=5, entity_id=ids["entity_id"]) >= 1

    with session_scope(factory) as s:
        stored = SqlAlchemyExportJobRepository(s).get(ids["entity_id"], job_id)
    assert stored is not None
    assert stored.status is ExportJobStatus.SUCCEEDED
    assert stored.content is not None
    assert stored.row_count is not None and stored.row_count > 0


def test_drain_records_failure_and_continues(runner_engine: Engine) -> None:
    ids = _seed(runner_engine)
    factory = build_session_factory(runner_engine)
    with session_scope(factory) as s:
        services = _services(s)
        bad = services.export_jobs.enqueue(
            ids["entity_id"],
            ExportKind.GENERAL_LEDGER,
            {
                "account_id": generate_uuid(),
                "start_date": "2026-01-01",
                "end_date": "2026-01-31",
            },
            ids["user_id"],
        )
        good = services.export_jobs.enqueue(
            ids["entity_id"],
            ExportKind.TRIAL_BALANCE,
            {"start_date": "2026-01-01", "end_date": "2026-01-31"},
            ids["user_id"],
        )
        bad_id, good_id = bad.id, good.id

    drain(factory, limit=5, entity_id=ids["entity_id"])

    with session_scope(factory) as s:
        repo = SqlAlchemyExportJobRepository(s)
        failed = repo.get(ids["entity_id"], bad_id)
        succeeded = repo.get(ids["entity_id"], good_id)
    assert failed is not None
    assert failed.status is ExportJobStatus.FAILED
    assert failed.error_code is not None
    assert succeeded is not None
    assert succeeded.status is ExportJobStatus.SUCCEEDED
