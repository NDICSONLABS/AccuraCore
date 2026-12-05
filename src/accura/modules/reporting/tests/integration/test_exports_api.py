from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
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
from accura.modules.reporting.application import manage_exports
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "exports-password-123456"


class _CurrencySource:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


def _audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"ex-{suffix}@example.com", "EX", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s, AccountingEntityDirectory(_CurrencySource(org)), _audit(s), Outbox(s)
        )
        bank = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        income = accounting.accounts.create(entity.id, "701", "Cotisations", AccountType.INCOME)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)
        for index, amount in enumerate(("100", "40")):
            journal = accounting.journals.create_draft(
                entity.id,
                f"J{index}-{suffix}",
                date(2026, 1, 10 + index),
                f"movement {index}",
                [
                    {"account_id": bank.id, "debit": Decimal(amount), "credit": Decimal("0")},
                    {"account_id": income.id, "debit": Decimal("0"), "credit": Decimal(amount)},
                ],
            )
            accounting.journals.post(s, journal.id, user.id)
    return {
        "email": user.email,
        "entity_id": entity.id,
        "bank_id": bank.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}/reports"


def _rows(resp: Any) -> list[list[str]]:
    text = resp.body.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def test_trial_balance_export_is_csv_with_metadata(reporting_engine: Engine, api: TestApp) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/export/trial-balance?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    assert resp.content_type == "text/csv"
    assert "attachment" in resp.content_disposition
    assert resp.headers["X-Report-Entity"] == ids["entity_id"]
    assert resp.headers["X-Report-Currency"] == "XAF"
    assert resp.headers["X-Report-Period-start"] == "2026-01-01"

    rows = _rows(resp)
    assert rows[0][0] == "Entity"
    blank = rows.index([])
    header = rows[blank + 1]
    assert header[0] == "account_code"
    data = rows[blank + 2 :]
    assert data[-1][0] == "TOTAL"
    assert len(data) == 3


def test_general_ledger_export_keeps_running_balance(
    reporting_engine: Engine, api: TestApp
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    resp = api.get(
        f"{_base(ids)}/export/general-ledger?account_id={ids['bank_id']}"
        "&start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
    )
    rows = _rows(resp)
    blank = rows.index([])
    data = rows[blank + 2 :]
    assert len(data) == 2
    assert Decimal(data[0][6]) == Decimal("100.0000")
    assert Decimal(data[1][6]) == Decimal("140.0000")


def test_export_limit_is_enforced(
    reporting_engine: Engine, api: TestApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = _seed(reporting_engine)
    headers = _login(api, ids["email"])
    monkeypatch.setattr(manage_exports, "MAX_EXPORT_ROWS", 1)
    denied = api.get(
        f"{_base(ids)}/export/general-ledger?account_id={ids['bank_id']}"
        "&start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 422
    assert denied.json["error"]["code"] == "EXPORT_LIMIT"


def test_cross_entity_export_denied(reporting_engine: Engine, api: TestApp) -> None:
    mine = _seed(reporting_engine)
    other = _seed(reporting_engine)
    headers = _login(api, mine["email"])
    denied = api.get(
        f"{_base(other)}/export/trial-balance?start_date=2026-01-01&end_date=2026-01-31",
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
