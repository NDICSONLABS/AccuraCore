from __future__ import annotations

import dataclasses
import os
from collections.abc import Iterator
from datetime import date, timedelta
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
from accura.modules.reporting.domain.export_jobs import (
    ExportJobStatus,
    ExportNotReadyError,
)
from accura.modules.reporting.domain.exports import ExportKind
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
from accura.shared_kernel.clock import utc_now
from accura.shared_kernel.errors import ValidationError
from accura.shared_kernel.ids import generate_uuid


@pytest.fixture(scope="module")
def lifecycle_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("export lifecycle tests require PostgreSQL")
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
        user = identity.manage_users.create(f"ej-{suffix}@example.com", "EJ", "pw-1234567890")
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
    return {"entity_id": entity.id, "user_id": user.id}


def test_enqueue_claim_produce_complete_download(lifecycle_engine: Engine) -> None:
    ids = _seed(lifecycle_engine)
    factory = build_session_factory(lifecycle_engine)
    entity_id, user_id = ids["entity_id"], ids["user_id"]
    params = {"start_date": "2026-01-01", "end_date": "2026-01-31"}

    with session_scope(factory) as s:
        job = _services(s).export_jobs.enqueue(entity_id, ExportKind.TRIAL_BALANCE, params, user_id)
        job_id = job.id
    assert job.status is ExportJobStatus.PENDING

    with session_scope(factory) as s:
        claimed = _services(s).export_jobs.claim_next(entity_id)
    assert claimed is not None
    assert claimed.id == job_id
    assert claimed.status is ExportJobStatus.RUNNING

    with session_scope(factory) as s:
        content, rows = _services(s).export_jobs.produce(claimed)
    assert rows > 0
    assert "account_code" in content

    with session_scope(factory) as s:
        done = _services(s).export_jobs.complete(entity_id, job_id, content, rows)
    assert done.status is ExportJobStatus.SUCCEEDED

    with session_scope(factory) as s:
        served = _services(s).export_jobs.download(entity_id, job_id)
    assert served.content == content


def test_download_before_completion_is_refused(lifecycle_engine: Engine) -> None:
    ids = _seed(lifecycle_engine)
    factory = build_session_factory(lifecycle_engine)
    with session_scope(factory) as s:
        services = _services(s)
        job = services.export_jobs.enqueue(
            ids["entity_id"],
            ExportKind.TRIAL_BALANCE,
            {"start_date": "2026-01-01", "end_date": "2026-01-31"},
            ids["user_id"],
        )
        with pytest.raises(ExportNotReadyError):
            services.export_jobs.download(ids["entity_id"], job.id)


def test_failure_is_recorded_in_a_fresh_transaction(lifecycle_engine: Engine) -> None:
    ids = _seed(lifecycle_engine)
    factory = build_session_factory(lifecycle_engine)
    with session_scope(factory) as s:
        job = _services(s).export_jobs.enqueue(
            ids["entity_id"],
            ExportKind.TRIAL_BALANCE,
            {"start_date": "2026-01-01", "end_date": "2026-01-31"},
            ids["user_id"],
        )
        job_id = job.id
    with session_scope(factory) as s:
        _services(s).export_jobs.claim_next(ids["entity_id"])
    with session_scope(factory) as s:
        failed = _services(s).export_jobs.mark_failed(
            ids["entity_id"], job_id, "EXPORT_FAILED", "producer crashed"
        )
    assert failed.status is ExportJobStatus.FAILED
    assert failed.error_code == "EXPORT_FAILED"


def test_invalid_parameters_rejected_at_enqueue(lifecycle_engine: Engine) -> None:
    ids = _seed(lifecycle_engine)
    factory = build_session_factory(lifecycle_engine)
    with session_scope(factory) as s:
        services = _services(s)
        with pytest.raises(ValidationError):
            services.export_jobs.enqueue(
                ids["entity_id"],
                ExportKind.GENERAL_LEDGER,
                {"start_date": "2026-01-01", "end_date": "2026-01-31"},
                ids["user_id"],
            )
        with pytest.raises(ValidationError):
            services.export_jobs.enqueue(
                ids["entity_id"],
                ExportKind.TRIAL_BALANCE,
                {"start_date": "2026-02-01", "end_date": "2026-01-01"},
                ids["user_id"],
            )


def test_expire_due_clears_content(lifecycle_engine: Engine) -> None:
    ids = _seed(lifecycle_engine)
    factory = build_session_factory(lifecycle_engine)
    entity_id = ids["entity_id"]
    with session_scope(factory) as s:
        job = _services(s).export_jobs.enqueue(
            entity_id,
            ExportKind.TRIAL_BALANCE,
            {"start_date": "2026-01-01", "end_date": "2026-01-31"},
            ids["user_id"],
        )
        job_id = job.id
    with session_scope(factory) as s:
        claimed = _services(s).export_jobs.claim_next(entity_id)
    assert claimed is not None
    with session_scope(factory) as s:
        _services(s).export_jobs.complete(entity_id, job_id, "csv-body", 1)

    with session_scope(factory) as s:
        repo = SqlAlchemyExportJobRepository(s)
        stored = repo.get(entity_id, job_id)
        assert stored is not None
        repo.save(dataclasses.replace(stored, expires_at=utc_now() - timedelta(hours=1)))

    with session_scope(factory) as s:
        assert _services(s).export_jobs.expire_due() >= 1

    with session_scope(factory) as s:
        expired = SqlAlchemyExportJobRepository(s).get(entity_id, job_id)
    assert expired is not None
    assert expired.status is ExportJobStatus.EXPIRED
    assert expired.content is None
