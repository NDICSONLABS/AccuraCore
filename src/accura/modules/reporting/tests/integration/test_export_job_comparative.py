from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Engine
from webtest import TestApp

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
from accura.modules.reporting.domain.export_jobs import ExportJobStatus
from accura.modules.reporting.infrastructure.export_runner import drain
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_repository import (
    SqlAlchemyExportJobRepository,
)
from accura.modules.reporting.public import install_sycebunol_definitions
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "export-job-comparative-password"


class _Currency:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        install_sycebunol_definitions(s)
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ejc-{suffix}@example.com", "EJC", PASSWORD)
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
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 12, 31)
        )
        accounting.periods.open(period.id)
        journal = accounting.journals.create_draft(
            entity.id,
            f"J-{suffix}",
            date(2026, 1, 10),
            "seed",
            [
                {"account_id": bank.id, "debit": Decimal("100"), "credit": Decimal("0")},
                {"account_id": equity.id, "debit": Decimal("0"), "credit": Decimal("100")},
            ],
        )
        accounting.journals.post(s, journal.id, user.id)
    return {"email": user.email, "entity_id": entity.id}


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": str(resp.json["csrf_token"])}


def _reports(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def test_comparative_bilan_job_completes(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    base = _reports(ids)
    api.post_json(
        f"{base}/configuration", {"result_presentation": "COMPUTED_RESULT"}, headers=headers
    )
    api.post_json(
        f"{base}/bilan-presentation", {"bilan_presentation": "COMPARATIVE"}, headers=headers
    )

    accepted = api.post_json(
        f"{base}/export-jobs",
        {
            "kind": "BILAN",
            "parameters": {"start_date": "2026-01-01", "end_date": "2026-12-31"},
        },
        headers=headers,
    )
    assert accepted.status_code == 202
    job = accepted.json
    assert job["parameters"]["fiscal_year_start_month"] == "1"
    assert job["parameters"]["fiscal_year_start_day"] == "1"

    factory = build_session_factory(reporting_engine)
    assert drain(factory, limit=5, entity_id=ids["entity_id"]) >= 1

    with session_scope(factory) as s:
        stored = SqlAlchemyExportJobRepository(s).get(ids["entity_id"], job["id"])
    assert stored is not None
    assert stored.status is ExportJobStatus.SUCCEEDED
    assert stored.content is not None
    assert "comparative_amount" in stored.content
    assert "2025-01-01" in stored.content


def test_client_supplied_fiscal_settings_are_discarded(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    accepted = api.post_json(
        f"{_reports(ids)}/export-jobs",
        {
            "kind": "BILAN",
            "parameters": {
                "start_date": "2026-01-01",
                "end_date": "2026-12-31",
                "fiscal_year_start_month": "7",
                "fiscal_year_start_day": "1",
            },
        },
        headers=headers,
    )
    assert accepted.status_code == 202
    parameters = accepted.json["parameters"]
    assert parameters["fiscal_year_start_month"] == "1"
    assert parameters["fiscal_year_start_day"] == "1"


def test_standard_bilan_job_still_completes(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    accepted = api.post_json(
        f"{_reports(ids)}/export-jobs",
        {
            "kind": "BILAN",
            "parameters": {"start_date": "2026-01-01", "end_date": "2026-12-31"},
        },
        headers=headers,
    )
    job_id = accepted.json["id"]
    factory = build_session_factory(reporting_engine)
    drain(factory, limit=5, entity_id=ids["entity_id"])
    with session_scope(factory) as s:
        stored = SqlAlchemyExportJobRepository(s).get(ids["entity_id"], job_id)
    assert stored is not None
    assert stored.status is ExportJobStatus.SUCCEEDED
