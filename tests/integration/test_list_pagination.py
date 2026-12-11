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
from accura.platform.database.session import build_session_factory
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "pagination-password-123456"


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


def _seed(engine: Engine) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    session = factory()
    try:
        identity = build_identity_use_cases(session)
        org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
        user = identity.manage_users.create(f"pg-{suffix}@example.com", "PG", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", user.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        accounting = build_accounting_use_cases(
            session,
            AccountingEntityDirectory(_Settings(org)),
            RecordingAuditSink(SqlAlchemyAuditStore(session), None),
            Outbox(session),
        )
        sales = build_sales_use_cases(
            session,
            SalesEntitySettings(_Settings(org)),
            SalesAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(session), None),
            Outbox(session),
        )
        for name in ("Cust C", "Cust A", "Cust B"):
            sales.customers.create(entity.id, f"{name} {suffix}")
        session.commit()
        return {"email": user.email, "entity_id": entity.id, "suffix": suffix}
    finally:
        session.close()


def _login(app: TestApp, email: str) -> dict[str, str]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": str(resp.json["csrf_token"])}


def test_pagination_is_stable_and_bounded(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/customers"

    first = test_app.get(f"{url}?limit=2&offset=0", headers=headers).json
    assert first["total"] == 3
    assert first["limit"] == 2
    assert len(first["customers"]) == 2

    second = test_app.get(f"{url}?limit=2&offset=2", headers=headers).json
    assert len(second["customers"]) == 1

    names = [c["name"] for c in first["customers"] + second["customers"]]
    assert names == sorted(names)
    assert len(set(names)) == 3


def test_pagination_bounds_are_validated(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/customers"
    for query in ("limit=0", "limit=501", "offset=-1", "limit=abc"):
        denied = test_app.get(f"{url}?{query}", headers=headers, expect_errors=True)
        assert denied.status_code == 422, query
