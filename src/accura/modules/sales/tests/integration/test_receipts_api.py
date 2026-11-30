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

PASSWORD = "receipts-password-123456"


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


def _seed(engine: Engine, *, advances: bool = False) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        creator = identity.manage_users.create(f"c-{suffix}@example.com", "C", PASSWORD)
        approver = identity.manage_users.create(f"a-{suffix}@example.com", "A", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", creator.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        org.manage_access.add_member(organization.id, approver.id, "admin", None)
        accounting = build_accounting_use_cases(
            s, OrganizationEntityDirectory(org.manage_entities), _audit(s), Outbox(s)
        )
        ar = accounting.accounts.create(entity.id, "411", "Customers", AccountType.ASSET)
        cash = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        revenue = accounting.accounts.create(entity.id, "701", "Sales", AccountType.INCOME)
        returns = accounting.accounts.create(entity.id, "709", "Returns", AccountType.INCOME)
        advance = accounting.accounts.create(
            entity.id, "419", "Customer advances", AccountType.LIABILITY
        )
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 5, 1), date(2026, 5, 31)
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
        sales.posting_config.set_receivable(entity.id, ar.id)
        if advances:
            sales.posting_config.set_advances(entity.id, advance.id, True)
        customer = sales.customers.create(entity.id, f"Customer {suffix}")
        invoice = sales.invoices.create_draft(
            entity.id,
            customer.id,
            f"INV-{suffix}",
            date(2026, 5, 10),
            date(2026, 6, 10),
            revenue.id,
            [{"description": "Service", "amount": "1000.00"}],
            creator.id,
        )
        sales.invoices.submit(entity.id, invoice.id, creator.id)
        sales.invoices.approve(entity.id, invoice.id, approver.id)
        sales.invoices.post(s, entity.id, invoice.id, approver.id)
    return {
        "creator": creator.email,
        "approver": approver.email,
        "entity_id": entity.id,
        "customer_id": customer.id,
        "invoice_id": invoice.id,
        "ar": ar.id,
        "cash": cash.id,
        "returns": returns.id,
        "advance": advance.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}"


def _receipt(api: TestApp, ids: dict[str, str], headers: dict[str, str], amount: str) -> str:
    resp = api.post_json(
        f"{_base(ids)}/receipts",
        {
            "customer_id": ids["customer_id"],
            "number": f"RC-{generate_uuid()[:8]}",
            "receipt_date": "2026-05-15",
            "amount": amount,
            "cash_account_id": ids["cash"],
        },
        headers=headers,
    )
    return str(resp.json["id"])


def _allocate(
    api: TestApp,
    ids: dict[str, str],
    headers: dict[str, str],
    receipt_id: str,
    amount: str,
    *,
    expect_errors: bool = False,
) -> Any:
    return api.post_json(
        f"{_base(ids)}/receipts/{receipt_id}/allocate",
        {"invoice_id": ids["invoice_id"], "amount": amount},
        headers=headers,
        expect_errors=expect_errors,
    )


def _outstanding(api: TestApp, ids: dict[str, str], headers: dict[str, str]) -> Decimal:
    resp = api.get(f"{_base(ids)}/invoices/{ids['invoice_id']}/outstanding", headers=headers)
    return Decimal(str(resp.json["outstanding"]))


def _credits(engine: Engine, entity_id: str, journal_id: str) -> dict[str, Decimal]:
    factory = build_session_factory(engine)
    totals: dict[str, Decimal] = {}
    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(s, _StubEntities(), _audit(s), Outbox(s))
        journal = accounting.journals.get(entity_id, journal_id)
        assert journal is not None
        for line in journal.lines:
            if line.credit > 0:
                totals[line.account_id] = totals.get(line.account_id, Decimal("0")) + line.credit
    return totals


def test_full_allocation_settles_invoice(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "1000.00")
    _allocate(api, ids, headers, receipt_id, "1000.00")
    posted = api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=headers)
    assert posted.json["status"] == "POSTED"
    assert _outstanding(api, ids, headers) == Decimal("0")


def test_partial_allocation_leaves_balance(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "400.00")
    _allocate(api, ids, headers, receipt_id, "400.00")
    api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=headers)
    assert _outstanding(api, ids, headers) == Decimal("600.0000")


def test_allocation_cannot_exceed_outstanding(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "2000.00")
    denied = _allocate(api, ids, headers, receipt_id, "1500.00", expect_errors=True)
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "ALLOCATION_LIMIT"


def test_allocation_cannot_exceed_receipt(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "300.00")
    denied = _allocate(api, ids, headers, receipt_id, "500.00", expect_errors=True)
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "ALLOCATION_LIMIT"


def test_unallocated_cash_credits_receivable(sales_engine: Engine, api: TestApp) -> None:
    """D-13 default: the whole receipt credits AR; allocations are sub-ledger only."""
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "1000.00")
    _allocate(api, ids, headers, receipt_id, "600.00")
    posted = api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=headers)
    assert posted.json["advances_account_id"] is None
    credits = _credits(sales_engine, ids["entity_id"], str(posted.json["journal_id"]))
    assert credits[ids["ar"]] == Decimal("1000.0000")
    assert ids["advance"] not in credits


def test_advances_mode_reclassifies_unallocated(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine, advances=True)
    headers = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, headers, "1000.00")
    _allocate(api, ids, headers, receipt_id, "600.00")
    posted = api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=headers)
    assert posted.json["advances_account_id"] == ids["advance"]
    credits = _credits(sales_engine, ids["entity_id"], str(posted.json["journal_id"]))
    assert credits[ids["ar"]] == Decimal("600.0000")
    assert credits[ids["advance"]] == Decimal("400.0000")


def _credit_note(api: TestApp, ids: dict[str, str], headers: dict[str, str], amount: str) -> str:
    resp = api.post_json(
        f"{_base(ids)}/credit-notes",
        {
            "customer_id": ids["customer_id"],
            "number": f"CN-{generate_uuid()[:8]}",
            "issue_date": "2026-05-20",
            "returns_account_id": ids["returns"],
            "invoice_id": ids["invoice_id"],
            "lines": [{"description": "Return", "amount": amount}],
        },
        headers=headers,
    )
    return str(resp.json["id"])


def test_credit_note_reduces_outstanding(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    note_id = _credit_note(api, ids, creator, "200.00")
    api.post_json(f"{_base(ids)}/credit-notes/{note_id}/submit", {}, headers=creator)
    approver = _login(api, ids["approver"])
    api.post_json(f"{_base(ids)}/credit-notes/{note_id}/approve", {}, headers=approver)
    posted = api.post_json(f"{_base(ids)}/credit-notes/{note_id}/post", {}, headers=approver)
    assert posted.json["status"] == "POSTED"
    assert _outstanding(api, ids, approver) == Decimal("800.0000")
    credits = _credits(sales_engine, ids["entity_id"], str(posted.json["journal_id"]))
    assert credits[ids["ar"]] == Decimal("200.0000")


def test_credit_note_cannot_exceed_outstanding(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    note_id = _credit_note(api, ids, creator, "1500.00")
    api.post_json(f"{_base(ids)}/credit-notes/{note_id}/submit", {}, headers=creator)
    approver = _login(api, ids["approver"])
    api.post_json(f"{_base(ids)}/credit-notes/{note_id}/approve", {}, headers=approver)
    denied = api.post_json(
        f"{_base(ids)}/credit-notes/{note_id}/post",
        {},
        headers=approver,
        expect_errors=True,
    )
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "CREDIT_LIMIT"


def test_duplicate_receipt_number_rejected(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    headers = _login(api, ids["creator"])
    number = f"RC-DUP-{ids['suffix']}"
    payload = {
        "customer_id": ids["customer_id"],
        "number": number,
        "receipt_date": "2026-05-15",
        "amount": "100.00",
        "cash_account_id": ids["cash"],
    }
    api.post_json(f"{_base(ids)}/receipts", payload, headers=headers)
    again = api.post_json(f"{_base(ids)}/receipts", payload, headers=headers, expect_errors=True)
    assert again.status_code == 422


def test_cross_entity_receipt_denied(sales_engine: Engine, api: TestApp) -> None:
    mine = _seed(sales_engine)
    other = _seed(sales_engine)
    headers = _login(api, mine["creator"])
    denied = api.post_json(
        f"{_base(other)}/receipts",
        {
            "customer_id": other["customer_id"],
            "number": f"RC-X-{generate_uuid()[:8]}",
            "receipt_date": "2026-05-15",
            "amount": "100.00",
            "cash_account_id": other["cash"],
        },
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403


def test_receipt_reversal_restores_outstanding(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, receipt_id, "1000.00")
    api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=creator)
    assert _outstanding(api, ids, creator) == Decimal("0")

    reversed_resp = api.post_json(
        f"{_base(ids)}/receipts/{receipt_id}/reverse",
        {"reason": "bounced cheque"},
        headers=creator,
    )
    assert reversed_resp.status_code == 200
    assert reversed_resp.json["status"] == "REVERSED"
    assert reversed_resp.json["reversal_journal_id"]
    assert _outstanding(api, ids, creator) == Decimal("1000.0000")

    again = api.post_json(
        f"{_base(ids)}/receipts/{receipt_id}/reverse",
        {"reason": "again"},
        headers=creator,
        expect_errors=True,
    )
    assert again.status_code == 409


def test_draft_receipt_cannot_be_reversed(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, creator, "100.00")
    denied = api.post_json(
        f"{_base(ids)}/receipts/{receipt_id}/reverse",
        {"reason": "mistake"},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 409


def test_receipt_reversal_requires_reason(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    receipt_id = _receipt(api, ids, creator, "100.00")
    api.post_json(f"{_base(ids)}/receipts/{receipt_id}/post", {}, headers=creator)
    denied = api.post_json(
        f"{_base(ids)}/receipts/{receipt_id}/reverse",
        {},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 422


def test_credit_note_reversal_restores_outstanding(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])

    note_id = _credit_note(api, ids, creator, "200.00")
    api.post_json(f"{_base(ids)}/credit-notes/{note_id}/submit", {}, headers=creator)
    approver_api.post_json(f"{_base(ids)}/credit-notes/{note_id}/approve", {}, headers=approver)
    posted = approver_api.post_json(
        f"{_base(ids)}/credit-notes/{note_id}/post", {}, headers=approver
    )
    assert posted.json["status"] == "POSTED"
    assert _outstanding(api, ids, creator) == Decimal("800.0000")

    reversed_resp = approver_api.post_json(
        f"{_base(ids)}/credit-notes/{note_id}/reverse",
        {"reason": "issued in error"},
        headers=approver,
    )
    assert reversed_resp.status_code == 200
    assert reversed_resp.json["status"] == "REVERSED"
    assert reversed_resp.json["reversal_journal_id"]
    assert _outstanding(api, ids, creator) == Decimal("1000.0000")

    again = approver_api.post_json(
        f"{_base(ids)}/credit-notes/{note_id}/reverse",
        {"reason": "again"},
        headers=approver,
        expect_errors=True,
    )
    assert again.status_code == 409


def test_draft_credit_note_cannot_be_reversed(sales_engine: Engine, api: TestApp) -> None:
    ids = _seed(sales_engine)
    creator = _login(api, ids["creator"])
    note_id = _credit_note(api, ids, creator, "100.00")
    denied = api.post_json(
        f"{_base(ids)}/credit-notes/{note_id}/reverse",
        {"reason": "mistake"},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 409
