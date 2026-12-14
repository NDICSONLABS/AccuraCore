from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.accounting.public import (
    AccountingUseCases,
    AccountType,
    PostJournalOnBehalf,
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
from accura.modules.purchasing.public import (
    AccountingAccountDirectory as PurchasingAccountDirectory,
)
from accura.modules.purchasing.public import (
    OrganizationEntitySettings as PurchasingEntitySettings,
)
from accura.modules.purchasing.public import build_purchasing_use_cases
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "purchasing-api-pagination-password"


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)


class _Accounts:
    def __init__(self, accounting: AccountingUseCases) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        return self._accounting.accounts.exists(entity_id, account_id)


def _seed(engine: Engine, suppliers: int, bills: int) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        user = identity.manage_users.create(f"pa-{suffix}@example.com", "PA", PASSWORD)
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
        payable = accounting.accounts.create(entity.id, "401", "AP", AccountType.LIABILITY)
        expense = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
        purchasing = build_purchasing_use_cases(
            s,
            PurchasingEntitySettings(_Settings(org)),
            PurchasingAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(s), None),
            Outbox(s),
        )
        purchasing.posting_config.set_payable(entity.id, payable.id)
        created = [
            purchasing.suppliers.create(entity.id, f"Sup {index:03d} {suffix}")
            for index in range(suppliers)
        ]
        for index in range(bills):
            purchasing.bills.create_draft(
                entity.id,
                created[0].id,
                f"BILL-{index:03d}-{suffix}",
                date(2026, 1, 10),
                date(2026, 1, 31),
                expense.id,
                [{"description": "Goods", "amount": Decimal("10")}],
                user.id,
            )
    return {"email": user.email, "entity_id": entity.id}


def _login(app: TestApp, email: str) -> dict[str, str]:
    resp = app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": str(resp.json["csrf_token"])}


def test_supplier_api_paging_covers_every_row_once(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine, suppliers=7, bills=0)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/suppliers"

    seen: list[str] = []
    for offset in (0, 3, 6):
        body = test_app.get(f"{url}?limit=3&offset={offset}", headers=headers).json
        assert body["total"] == 7
        assert body["limit"] == 3
        assert body["offset"] == offset
        seen.extend(row["id"] for row in body["suppliers"])

    assert len(seen) == 7
    assert len(set(seen)) == 7
    assert test_app.get(f"{url}?limit=3&offset=9", headers=headers).json["suppliers"] == []


def test_bill_api_paging_is_ordered_and_reports_total(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine, suppliers=1, bills=5)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/bills"

    first = test_app.get(f"{url}?limit=2&offset=0", headers=headers).json
    second = test_app.get(f"{url}?limit=2&offset=2", headers=headers).json
    third = test_app.get(f"{url}?limit=2&offset=4", headers=headers).json

    assert first["total"] == second["total"] == third["total"] == 5
    numbers = [b["number"] for b in (*first["bills"], *second["bills"], *third["bills"])]
    assert len(numbers) == 5
    assert numbers == sorted(numbers)
    assert len(third["bills"]) == 1
    assert all("official_number" in b for b in first["bills"])


def test_paging_bounds_are_validated(test_app: TestApp, db_engine: Engine) -> None:
    ids = _seed(db_engine, suppliers=1, bills=0)
    headers = _login(test_app, ids["email"])
    url = f"/api/v1/entities/{ids['entity_id']}/suppliers"
    for query in ("limit=0", "limit=501", "offset=-1", "limit=abc"):
        denied = test_app.get(f"{url}?{query}", headers=headers, expect_errors=True)
        assert denied.status_code == 422, query
