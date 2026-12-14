from __future__ import annotations

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.accounting.public import (
    OrganizationEntityDirectory as AccountingEntityDirectory,
)
from accura.modules.accounting.public import (
    PostJournalOnBehalf,
    build_accounting_use_cases,
)
from accura.modules.audit.public import RecordingAuditSink, SqlAlchemyAuditStore
from accura.modules.identity.public import (
    SqlAlchemyUserDirectory,
    build_identity_use_cases,
)
from accura.modules.organization.public import build_organization_use_cases
from accura.modules.sales.public import (
    AccountingAccountDirectory as SalesAccountDirectory,
)
from accura.modules.sales.public import (
    OrganizationEntitySettings as SalesEntitySettings,
)
from accura.modules.sales.public import build_sales_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "sql-pagination-password-123456"


class _Settings:
    def __init__(self, org: object) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        from accura.modules.organization.public import OrganizationUseCases

        assert isinstance(self._org, OrganizationUseCases)
        return self._org.manage_entities.currency_for(entity_id)

    def approval_required(self, entity_id: str) -> bool:
        return False


class _Accounts:
    def __init__(self, accounting: object) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        from accura.modules.accounting.public import AccountingUseCases

        assert isinstance(self._accounting, AccountingUseCases)
        return self._accounting.accounts.exists(entity_id, account_id)


def _seed(engine: Engine, count: int) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"sp-{suffix}@example.com", "SP", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            s,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        sales = build_sales_use_cases(
            s,
            SalesEntitySettings(_Settings(org)),
            SalesAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        for index in range(count):
            sales.customers.create(entity.id, f"Cust {index:03d} {suffix}")
    return {"email": user.email, "entity_id": entity.id}


def _login(app: TestApp, email: str) -> dict[str, str]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": str(resp.json["csrf_token"])}


def test_sql_paging_covers_every_row_exactly_once(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine, 7)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/customers"

    seen: list[str] = []
    for offset in (0, 3, 6):
        body = test_app.get(f"{url}?limit=3&offset={offset}", headers=headers).json
        assert body["total"] == 7
        assert body["limit"] == 3
        assert body["offset"] == offset
        seen.extend(row["id"] for row in body["customers"])

    assert len(seen) == 7
    assert len(set(seen)) == 7

    past_end = test_app.get(f"{url}?limit=3&offset=9", headers=headers).json
    assert past_end["total"] == 7
    assert past_end["customers"] == []


def test_empty_collection_reports_zero_total(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine, 0)
    headers = _login(test_app, ids["email"])
    body = test_app.get(f"/api/v1/entities/{ids['entity_id']}/invoices", headers=headers).json
    assert body["total"] == 0
    assert body["invoices"] == []
