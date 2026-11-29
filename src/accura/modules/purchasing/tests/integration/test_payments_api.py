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

PASSWORD = "payments-password-123456"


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


class _StubEntities:
    def get_currency_code(self, entity_id: str) -> str:
        return "XAF"


def _audit(session: Session) -> RecordingAuditSink:
    return RecordingAuditSink(SqlAlchemyAuditStore(session), None)


def _seed(
    engine: Engine,
    *,
    prepayments: bool = False,
    payment_approval_required: bool = True,
) -> dict[str, str]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        identity = build_identity_use_cases(s)
        org = build_organization_use_cases(s, SqlAlchemyUserDirectory(s))
        creator = identity.manage_users.create(f"pc-{suffix}@example.com", "C", PASSWORD)
        approver = identity.manage_users.create(f"pa-{suffix}@example.com", "A", PASSWORD)
        organization = org.manage_organization.create(f"Org {suffix}", creator.id)
        entity = org.manage_entities.create(
            organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
        )
        org.manage_access.add_member(organization.id, approver.id, "admin", None)
        accounting = build_accounting_use_cases(
            s, OrganizationEntityDirectory(_Settings(org)), _audit(s), Outbox(s)
        )
        payable = accounting.accounts.create(entity.id, "401", "Suppliers", AccountType.LIABILITY)
        cash = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
        expense = accounting.accounts.create(entity.id, "601", "Purchases", AccountType.EXPENSE)
        prepay = accounting.accounts.create(
            entity.id, "409", "Supplier prepayments", AccountType.ASSET
        )
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 7, 1), date(2026, 7, 31)
        )
        accounting.periods.open(period.id)
        purchasing = build_purchasing_use_cases(
            s,
            PurchasingEntitySettings(_Settings(org)),
            PurchasingAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            _audit(s),
            Outbox(s),
        )
        purchasing.posting_config.set_payable(entity.id, payable.id)
        if prepayments:
            purchasing.posting_config.set_prepayments(entity.id, prepay.id, True)
        if not payment_approval_required:
            purchasing.posting_config.set_payment_approval(entity.id, False)
        supplier = purchasing.suppliers.create(entity.id, f"Supplier {suffix}")
        bill = purchasing.bills.create_draft(
            entity.id,
            supplier.id,
            f"BILL-{suffix}",
            date(2026, 7, 10),
            date(2026, 8, 10),
            expense.id,
            [{"description": "Goods", "amount": "1000.00"}],
            creator.id,
        )
        purchasing.bills.submit(entity.id, bill.id, creator.id)
        purchasing.bills.approve(entity.id, bill.id, approver.id)
        purchasing.bills.post(s, entity.id, bill.id, approver.id)
    return {
        "creator": creator.email,
        "approver": approver.email,
        "entity_id": entity.id,
        "supplier_id": supplier.id,
        "bill_id": bill.id,
        "payable": payable.id,
        "cash": cash.id,
        "prepay": prepay.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}"


def _payment_payload(ids: dict[str, str], amount: str, number: str | None = None) -> dict[str, Any]:
    return {
        "supplier_id": ids["supplier_id"],
        "number": number or f"PAY-{generate_uuid()[:8]}",
        "payment_date": "2026-07-15",
        "amount": amount,
        "cash_account_id": ids["cash"],
    }


def _payment(
    api: TestApp,
    ids: dict[str, str],
    headers: dict[str, str],
    amount: str,
    number: str | None = None,
) -> str:
    resp = api.post_json(
        f"{_base(ids)}/payments", _payment_payload(ids, amount, number), headers=headers
    )
    return str(resp.json["id"])


def _allocate(
    api: TestApp,
    ids: dict[str, str],
    headers: dict[str, str],
    payment_id: str,
    amount: str,
    *,
    expect_errors: bool = False,
) -> Any:
    return api.post_json(
        f"{_base(ids)}/payments/{payment_id}/allocate",
        {"bill_id": ids["bill_id"], "amount": amount},
        headers=headers,
        expect_errors=expect_errors,
    )


def _outstanding(api: TestApp, ids: dict[str, str], headers: dict[str, str]) -> Decimal:
    resp = api.get(f"{_base(ids)}/bills/{ids['bill_id']}/outstanding", headers=headers)
    return Decimal(str(resp.json["outstanding"]))


def _journal_totals(
    engine: Engine, entity_id: str, journal_id: str
) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
    factory = build_session_factory(engine)
    debits: dict[str, Decimal] = {}
    credits: dict[str, Decimal] = {}
    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(s, _StubEntities(), _audit(s), Outbox(s))
        journal = accounting.journals.get(entity_id, journal_id)
        assert journal is not None
        for line in journal.lines:
            if line.debit > 0:
                debits[line.account_id] = debits.get(line.account_id, Decimal("0")) + line.debit
            if line.credit > 0:
                credits[line.account_id] = credits.get(line.account_id, Decimal("0")) + line.credit
    return debits, credits


def _approve_and_post(
    approver_api: TestApp, ids: dict[str, str], approver: dict[str, str], payment_id: str
) -> Any:
    approver_api.post_json(f"{_base(ids)}/payments/{payment_id}/approve", {}, headers=approver)
    return approver_api.post_json(f"{_base(ids)}/payments/{payment_id}/post", {}, headers=approver)


def test_full_allocation_settles_bill(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, payment_id, "1000.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    posted = _approve_and_post(approver_api, ids, approver, payment_id)
    assert posted.json["status"] == "POSTED"
    assert _outstanding(api, ids, creator) == Decimal("0")


def test_partial_allocation_leaves_balance(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "400.00")
    _allocate(api, ids, creator, payment_id, "400.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    _approve_and_post(approver_api, ids, approver, payment_id)
    assert _outstanding(api, ids, creator) == Decimal("600.0000")


def test_allocation_cannot_exceed_outstanding(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    payment_id = _payment(api, ids, creator, "2000.00")
    denied = _allocate(api, ids, creator, payment_id, "1500.00", expect_errors=True)
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "PAYMENT_ALLOCATION_LIMIT"


def test_allocation_cannot_exceed_payment(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    payment_id = _payment(api, ids, creator, "300.00")
    denied = _allocate(api, ids, creator, payment_id, "500.00", expect_errors=True)
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "PAYMENT_ALLOCATION_LIMIT"


def test_creator_cannot_approve_payment_by_default(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    payment_id = _payment(api, ids, creator, "1000.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    denied = api.post_json(
        f"{_base(ids)}/payments/{payment_id}/approve",
        {},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "SEPARATION_OF_DUTIES"


def test_creator_may_approve_and_post_when_bypassed(
    purchasing_engine: Engine, api: TestApp
) -> None:
    """D-16 bypass: creator approves and posts their own payment."""
    ids = _seed(purchasing_engine, payment_approval_required=False)
    creator = _login(api, ids["creator"])
    payment_id = _payment(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, payment_id, "1000.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    approved = api.post_json(f"{_base(ids)}/payments/{payment_id}/approve", {}, headers=creator)
    assert approved.status_code == 200
    assert approved.json["status"] == "APPROVED"
    posted = api.post_json(f"{_base(ids)}/payments/{payment_id}/post", {}, headers=creator)
    assert posted.status_code == 200
    assert posted.json["status"] == "POSTED"
    assert _outstanding(api, ids, creator) == Decimal("0")


def test_unallocated_debits_payable_by_default(purchasing_engine: Engine, api: TestApp) -> None:
    """D-15 default: the whole payment debits AP; allocations are sub-ledger only."""
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, payment_id, "600.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    posted = _approve_and_post(approver_api, ids, approver, payment_id)
    assert posted.json["prepayments_account_id"] is None
    debits, credits = _journal_totals(
        purchasing_engine, ids["entity_id"], str(posted.json["journal_id"])
    )
    assert debits[ids["payable"]] == Decimal("1000.0000")
    assert credits[ids["cash"]] == Decimal("1000.0000")
    assert ids["prepay"] not in debits


def test_prepayments_mode_reclassifies_unallocated(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine, prepayments=True)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, payment_id, "600.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    posted = _approve_and_post(approver_api, ids, approver, payment_id)
    assert posted.json["prepayments_account_id"] == ids["prepay"]
    debits, credits = _journal_totals(
        purchasing_engine, ids["entity_id"], str(posted.json["journal_id"])
    )
    assert debits[ids["payable"]] == Decimal("600.0000")
    assert debits[ids["prepay"]] == Decimal("400.0000")
    assert credits[ids["cash"]] == Decimal("1000.0000")


def test_duplicate_payment_number_rejected(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    number = f"PAY-DUP-{ids['suffix']}"
    _payment(api, ids, creator, "100.00", number)
    again = api.post_json(
        f"{_base(ids)}/payments",
        _payment_payload(ids, "100.00", number),
        headers=creator,
        expect_errors=True,
    )
    assert again.status_code == 422


def test_cross_entity_payment_denied(purchasing_engine: Engine, api: TestApp) -> None:
    mine = _seed(purchasing_engine)
    other = _seed(purchasing_engine)
    headers = _login(api, mine["creator"])
    denied = api.post_json(
        f"{_base(other)}/payments",
        _payment_payload(other, "100.00"),
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "FORBIDDEN"


def test_payment_reversal_restores_outstanding(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "1000.00")
    _allocate(api, ids, creator, payment_id, "1000.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    _approve_and_post(approver_api, ids, approver, payment_id)
    assert _outstanding(api, ids, creator) == Decimal("0")

    reversed_resp = approver_api.post_json(
        f"{_base(ids)}/payments/{payment_id}/reverse",
        {"reason": "stopped payment"},
        headers=approver,
    )
    assert reversed_resp.status_code == 200
    assert reversed_resp.json["status"] == "REVERSED"
    assert reversed_resp.json["reversal_journal_id"]
    assert _outstanding(api, ids, creator) == Decimal("1000.0000")

    again = approver_api.post_json(
        f"{_base(ids)}/payments/{payment_id}/reverse",
        {"reason": "again"},
        headers=approver,
        expect_errors=True,
    )
    assert again.status_code == 409


def test_draft_payment_cannot_be_reversed(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    payment_id = _payment(api, ids, creator, "100.00")
    denied = api.post_json(
        f"{_base(ids)}/payments/{payment_id}/reverse",
        {"reason": "mistake"},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 409


def test_payment_reversal_requires_reason(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    payment_id = _payment(api, ids, creator, "100.00")
    api.post_json(f"{_base(ids)}/payments/{payment_id}/submit", {}, headers=creator)
    _approve_and_post(approver_api, ids, approver, payment_id)
    denied = approver_api.post_json(
        f"{_base(ids)}/payments/{payment_id}/reverse",
        {},
        headers=approver,
        expect_errors=True,
    )
    assert denied.status_code == 422
