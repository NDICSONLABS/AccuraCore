from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session
from webtest import TestApp

from accura.modules.accounting.public import (
    AccountingUseCases,
    AccountType,
    Journal,
    JournalStatus,
    OrganizationEntityDirectory,
    PostJournalOnBehalf,
    build_accounting_use_cases,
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
from accura.modules.sales.public import (
    AccountingAccountDirectory,
    OrganizationEntitySettings,
    build_sales_use_cases,
)
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "sales-password-123456"


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)

    def approval_required(self, entity_id: str) -> bool:
        return self._org.manage_entities.approval_required(entity_id)


class _Accounts:
    def __init__(self, accounting: AccountingUseCases) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        return self._accounting.accounts.exists(entity_id, account_id)


class _StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


def _audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def _seed(
    engine: Engine, *, approval_required: bool = True, configure_posting: bool = True
) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        creator = identity.manage_users.create(f"creator-{suffix}@example.com", "Creator", PASSWORD)
        approver = identity.manage_users.create(
            f"approver-{suffix}@example.com", "Approver", PASSWORD
        )
        organization = org.manage_organization.create(f"Org {suffix}", creator.id)
        entity = org.manage_entities.create(
            organization.id,
            "Entity",
            "CM",
            "SYCEBNL",
            "XAF",
            "Africa/Douala",
            1,
            1,
            approval_required,
        )
        org.manage_access.add_member(organization.id, approver.id, "admin", None)
        accounting = build_accounting_use_cases(
            s, OrganizationEntityDirectory(org.manage_entities), _audit(s), Outbox(s)
        )
        receivable = accounting.accounts.create(entity.id, "411", "Customers", AccountType.ASSET)
        revenue = accounting.accounts.create(entity.id, "701", "Sales", AccountType.INCOME)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 4, 1), date(2026, 4, 30)
        )
        accounting.periods.open(period.id)
        sales = build_sales_use_cases(
            s,
            OrganizationEntitySettings(_Settings(org)),
            AccountingAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            _audit(s),
            Outbox(s),
        )
        customer = sales.customers.create(entity.id, f"Customer {suffix}")
        if configure_posting:
            sales.posting_config.set_receivable(entity.id, receivable.id)
    return {
        "creator": creator.email,
        "approver": approver.email,
        "entity_id": entity.id,
        "org_id": organization.id,
        "customer_id": customer.id,
        "receivable_id": receivable.id,
        "revenue_id": revenue.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}"


def _invoice_payload(ids: dict[str, str], number: str | None = None) -> dict[str, Any]:
    return {
        "customer_id": ids["customer_id"],
        "number": number or f"INV-{generate_uuid()[:8]}",
        "issue_date": "2026-04-10",
        "due_date": "2026-05-10",
        "revenue_account_id": ids["revenue_id"],
        "lines": [{"description": "Service", "amount": "1000.00"}],
    }


def _create_and_submit(api: TestApp, ids: dict[str, str], headers: dict[str, str]) -> str:
    created = api.post_json(f"{_base(ids)}/invoices", _invoice_payload(ids), headers=headers)
    invoice_id = str(created.json["id"])
    submitted = api.post_json(f"{_base(ids)}/invoices/{invoice_id}/submit", {}, headers=headers)
    assert submitted.json["status"] == "AWAITING_APPROVAL"
    return invoice_id


def _read_journal(engine: Engine, entity_id: str, journal_id: str) -> Journal | None:
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(s, _StubEntities(), _audit(s), Outbox(s))
        return accounting.journals.get(entity_id, journal_id)


def _journal_count(engine: Engine, entity_id: str) -> int:
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(s, _StubEntities(), _audit(s), Outbox(s))
        return len(accounting.journals.list(entity_id))


def test_account_creation_over_http(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    created = api.post_json(
        f"{_base(ids)}/accounts",
        {"code": "521", "name": "Bank", "type": "ASSET"},
        headers=headers,
    )
    assert created.status_code == 200
    assert created.json["code"] == "521"
    invalid = api.post_json(
        f"{_base(ids)}/accounts",
        {"code": "999", "name": "Bad", "type": "NOT_A_TYPE"},
        headers=headers,
        expect_errors=True,
    )
    assert invalid.status_code == 422


def test_duplicate_customer_name_rejected(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    name = f"Duplicate {ids['suffix']}"
    api.post_json(f"{_base(ids)}/customers", {"name": name}, headers=headers)
    again = api.post_json(
        f"{_base(ids)}/customers", {"name": name}, headers=headers, expect_errors=True
    )
    assert again.status_code == 422


def test_duplicate_invoice_number_rejected(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    number = f"INV-DUP-{ids['suffix']}"
    api.post_json(f"{_base(ids)}/invoices", _invoice_payload(ids, number), headers=headers)
    again = api.post_json(
        f"{_base(ids)}/invoices",
        _invoice_payload(ids, number),
        headers=headers,
        expect_errors=True,
    )
    assert again.status_code == 422


def test_creator_cannot_approve_when_required(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator_headers = _login(api, ids["creator"])
    invoice_id = _create_and_submit(api, ids, creator_headers)
    denied = api.post_json(
        f"{_base(ids)}/invoices/{invoice_id}/approve",
        {},
        headers=creator_headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "SEPARATION_OF_DUTIES"

    approver_headers = _login(api, ids["approver"])
    approved = api.post_json(
        f"{_base(ids)}/invoices/{invoice_id}/approve", {}, headers=approver_headers
    )
    assert approved.json["status"] == "APPROVED"


def test_self_approval_allowed_when_not_required(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine, approval_required=False)
    headers = _login(api, ids["creator"])
    invoice_id = _create_and_submit(api, ids, headers)
    approved = api.post_json(f"{_base(ids)}/invoices/{invoice_id}/approve", {}, headers=headers)
    assert approved.status_code == 200
    assert approved.json["status"] == "APPROVED"


def test_posting_requires_configuration(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine, configure_posting=False)
    creator_headers = _login(api, ids["creator"])
    invoice_id = _create_and_submit(api, ids, creator_headers)
    approver_headers = _login(api, ids["approver"])
    api.post_json(f"{_base(ids)}/invoices/{invoice_id}/approve", {}, headers=approver_headers)
    blocked = api.post_json(
        f"{_base(ids)}/invoices/{invoice_id}/post",
        {},
        headers=approver_headers,
        expect_errors=True,
    )
    assert blocked.status_code == 409
    assert blocked.json["error"]["code"] == "POSTING_CONFIG_MISSING"
    assert _journal_count(sales_engine, ids["entity_id"]) == 0


def test_post_before_approval_rejected(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    invoice_id = _create_and_submit(api, ids, headers)
    blocked = api.post_json(
        f"{_base(ids)}/invoices/{invoice_id}/post",
        {},
        headers=headers,
        expect_errors=True,
    )
    assert blocked.status_code == 409
    assert blocked.json["error"]["code"] == "INVOICE_STATE"
    assert _journal_count(sales_engine, ids["entity_id"]) == 0


def test_posting_creates_balanced_journal(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator_headers = _login(api, ids["creator"])
    invoice_id = _create_and_submit(api, ids, creator_headers)
    approver_headers = _login(api, ids["approver"])
    api.post_json(f"{_base(ids)}/invoices/{invoice_id}/approve", {}, headers=approver_headers)
    posted = api.post_json(f"{_base(ids)}/invoices/{invoice_id}/post", {}, headers=approver_headers)
    assert posted.status_code == 200
    assert posted.json["status"] == "POSTED"
    journal_id = posted.json["journal_id"]
    assert journal_id

    journal = _read_journal(sales_engine, ids["entity_id"], journal_id)
    assert journal is not None
    assert journal.status is JournalStatus.POSTED
    assert journal.total_debits() == Decimal("1000.0000")
    assert journal.total_credits() == Decimal("1000.0000")

    repeat = api.post_json(
        f"{_base(ids)}/invoices/{invoice_id}/post",
        {},
        headers=approver_headers,
        expect_errors=True,
    )
    assert repeat.status_code == 409
    assert _journal_count(sales_engine, ids["entity_id"]) == 1


def test_cross_entity_access_denied(sales_engine: Engine, api: TestApp) -> None:
    mine = _seed(sales_engine)
    other = _seed(sales_engine)
    headers = _login(api, mine["creator"])
    denied = api.post_json(
        f"{_base(other)}/customers",
        {"name": "Intruder"},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "FORBIDDEN"
