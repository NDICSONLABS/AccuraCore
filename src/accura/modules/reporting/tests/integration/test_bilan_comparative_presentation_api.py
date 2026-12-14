from __future__ import annotations

import csv
import io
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
from accura.modules.reporting.public import install_sycebunol_definitions
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "bilan-comparative-presentation-password"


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
        user = identity.manage_users.create(f"bcp-{suffix}@example.com", "BCP", PASSWORD)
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


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def test_standard_is_default_and_csv_contract_is_versioned(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    base = _base(ids)

    config = api.get(f"{base}/bilan-presentation", headers=headers).json
    assert config["bilan_presentation"] == "STANDARD"

    report = api.get(
        f"{base}/bilan?start_date=2026-01-01&end_date=2026-12-31", headers=headers
    ).json
    assert report["presentation"] == "STANDARD"
    assert report["comparative_start_date"] is None
    assert report["comparative_end_date"] is None
    assert report["comparative_controls"] == []
    assert all(line["comparative_amount"] is None for line in report["lines"])

    exported = api.get(
        f"{base}/export/bilan?start_date=2026-01-01&end_date=2026-12-31", headers=headers
    )
    assert exported.content_type == "text/csv"
    assert exported.headers["X-Report-Schema-version"] == "3"
    rows = list(csv.reader(io.StringIO(exported.text)))
    header = rows[rows.index([]) + 1]
    assert "comparative_gross" in header
    assert "comparative_contra" in header
    assert "comparative_amount" in header


def test_comparative_mode_is_visible_in_json_and_csv(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    base = _base(ids)

    api.post_json(
        f"{base}/configuration", {"result_presentation": "COMPUTED_RESULT"}, headers=headers
    )
    updated = api.post_json(
        f"{base}/bilan-presentation", {"bilan_presentation": "COMPARATIVE"}, headers=headers
    ).json
    assert updated["bilan_presentation"] == "COMPARATIVE"

    report = api.get(
        f"{base}/bilan?start_date=2026-01-01&end_date=2026-12-31", headers=headers
    ).json
    assert report["presentation"] == "COMPARATIVE"
    assert report["comparative_start_date"] == "2025-01-01"
    assert report["comparative_end_date"] == "2025-12-31"
    assert len(report["comparative_controls"]) == 1
    assert all(line["comparative_amount"] is not None for line in report["lines"])

    exported = api.get(
        f"{base}/export/bilan?start_date=2026-01-01&end_date=2026-12-31", headers=headers
    )
    assert exported.headers["X-Report-Presentation"] == "COMPARATIVE"
    assert exported.headers["X-Report-Comparative-period-start"] == "2025-01-01"
    assert exported.headers["X-Report-Comparative-period-end"] == "2025-12-31"
    rows = list(csv.reader(io.StringIO(exported.text)))
    header = rows[rows.index([]) + 1]
    data = rows[rows.index([]) + 2 :]
    bw = next(row for row in data if row[header.index("ref")] == "BW")
    assert bw[header.index("amount")] != ""
    assert bw[header.index("comparative_amount")] != ""


def test_invalid_bilan_presentation_rejected(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    denied = api.post_json(
        f"{_base(ids)}/bilan-presentation",
        {"bilan_presentation": "SIDE_BY_SIDE"},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
