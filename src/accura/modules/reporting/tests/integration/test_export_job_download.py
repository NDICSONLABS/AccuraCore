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
from accura.modules.reporting.infrastructure.export_runner import drain
from accura.modules.reporting.infrastructure.sqlalchemy.export_job_repository import (
    SqlAlchemyExportJobRepository,
)
from accura.modules.reporting.public import install_sycebunol_definitions
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "export-job-download-password"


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
        user = identity.manage_users.create(f"ejd-{suffix}@example.com", "EJD", PASSWORD)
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
    """Sign in. NOTE: TestApp keeps a cookie jar, so this replaces the session."""
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": str(resp.json["csrf_token"])}


def _enqueue(api: TestApp, ids: dict[str, str], headers: dict[str, str]) -> str:
    accepted = api.post_json(
        f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs",
        {
            "kind": "BILAN",
            "parameters": {"start_date": "2026-01-01", "end_date": "2026-12-31"},
        },
        headers=headers,
    )
    assert accepted.status_code == 202
    return str(accepted.json["id"])


def test_download_before_completion_is_conflict(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    job_id = _enqueue(api, ids, headers)
    denied = api.get(
        f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs/{job_id}/download",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "EXPORT_NOT_READY"


def test_download_after_completion_returns_stored_content(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    job_id = _enqueue(api, ids, headers)
    factory = build_session_factory(reporting_engine)
    assert drain(factory, limit=5, entity_id=ids["entity_id"]) >= 1

    with session_scope(factory) as s:
        stored = SqlAlchemyExportJobRepository(s).get(ids["entity_id"], job_id)
    assert stored is not None
    assert stored.content is not None

    resp = api.get(
        f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs/{job_id}/download",
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.content_type == "text/csv"
    assert resp.content_disposition == f'attachment; filename="export-bilan-{job_id}.csv"'
    assert resp.headers["X-Report-Job-Id"] == job_id
    assert resp.body.decode("utf-8-sig") == stored.content


def test_download_of_other_entity_job_is_forbidden(reporting_engine: Engine, api: TestApp) -> None:
    """Enqueue as the other user FIRST, then sign in as mine LAST.

    TestApp shares one cookie jar. Signing in as the other user after mine would
    silently switch the session, and the request would be authorized instead of
    denied. Ordering is the fix; the CSRF header alone does not identify a user.
    """
    other = _seed(reporting_engine)
    other_headers = _login(api, other["email"])
    other_job = _enqueue(api, other, other_headers)

    mine = _seed(reporting_engine)
    headers = _login(api, mine["email"])

    denied = api.get(
        f"/api/v1/entities/{other['entity_id']}/reports/export-jobs/{other_job}/download",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403


def test_download_of_unknown_job_is_validation_error(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    missing = api.get(
        f"/api/v1/entities/{ids['entity_id']}/reports/export-jobs/{generate_uuid()}/download",
        headers=headers,
        expect_errors=True,
    )
    assert missing.status_code == 422
