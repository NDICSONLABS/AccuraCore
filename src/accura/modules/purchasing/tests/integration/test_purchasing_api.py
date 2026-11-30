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

PASSWORD = "purchasing-password-123456"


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


def _seed(engine: Engine, *, configure_posting: bool = True) -> dict[str, str]:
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
        expense = accounting.accounts.create(entity.id, "601", "Purchases", AccountType.EXPENSE)
        returns = accounting.accounts.create(
            entity.id, "609", "Purchase returns", AccountType.EXPENSE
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
        if configure_posting:
            purchasing.posting_config.set_payable(entity.id, payable.id)
        supplier = purchasing.suppliers.create(entity.id, f"Supplier {suffix}")
    return {
        "creator": creator.email,
        "approver": approver.email,
        "entity_id": entity.id,
        "supplier_id": supplier.id,
        "payable": payable.id,
        "expense": expense.id,
        "returns": returns.id,
        "suffix": suffix,
    }


def _login(api: TestApp, email: str) -> dict[str, str]:
    resp = api.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    body: dict[str, Any] = resp.json
    return {"X-CSRF-Token": str(body["csrf_token"])}


def _base(ids: dict[str, str]) -> str:
    return f"/api/v1/entities/{ids['entity_id']}"


def _bill_payload(ids: dict[str, str], number: str | None = None) -> dict[str, Any]:
    return {
        "supplier_id": ids["supplier_id"],
        "number": number or f"BILL-{generate_uuid()[:8]}",
        "issue_date": "2026-07-10",
        "due_date": "2026-08-10",
        "expense_account_id": ids["expense"],
        "lines": [{"description": "Goods", "amount": "1000.00"}],
    }


def _submit_bill(
    api: TestApp, ids: dict[str, str], headers: dict[str, str], number: str | None = None
) -> str:
    created = api.post_json(f"{_base(ids)}/bills", _bill_payload(ids, number), headers=headers)
    bill_id = str(created.json["id"])
    submitted = api.post_json(f"{_base(ids)}/bills/{bill_id}/submit", {}, headers=headers)
    assert submitted.json["status"] == "AWAITING_APPROVAL"
    return bill_id


def _approve_and_post(
    api: TestApp, ids: dict[str, str], headers: dict[str, str], bill_id: str
) -> Any:
    api.post_json(f"{_base(ids)}/bills/{bill_id}/approve", {}, headers=headers)
    return api.post_json(f"{_base(ids)}/bills/{bill_id}/post", {}, headers=headers)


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


def _journal_count(engine: Engine, entity_id: str) -> int:
    factory = build_session_factory(engine)
    with session_scope(factory) as s:
        accounting = build_accounting_use_cases(s, _StubEntities(), _audit(s), Outbox(s))
        return len(accounting.journals.list(entity_id))


def test_supplier_create_and_list(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    headers = _login(api, ids["creator"])
    name = f"Supplier extra {ids['suffix']}"
    created = api.post_json(f"{_base(ids)}/suppliers", {"name": name}, headers=headers)
    assert created.status_code == 200
    listed = api.get(f"{_base(ids)}/suppliers", headers=headers)
    names = {s["name"] for s in listed.json["suppliers"]}
    assert name in names


def test_duplicate_supplier_name_rejected(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    headers = _login(api, ids["creator"])
    name = f"Dup supplier {ids['suffix']}"
    api.post_json(f"{_base(ids)}/suppliers", {"name": name}, headers=headers)
    again = api.post_json(
        f"{_base(ids)}/suppliers", {"name": name}, headers=headers, expect_errors=True
    )
    assert again.status_code == 422


def test_bill_posts_balanced_journal(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    bill_id = _submit_bill(api, ids, creator)
    approver = _login(api, ids["approver"])
    posted = _approve_and_post(api, ids, approver, bill_id)
    assert posted.json["status"] == "POSTED"
    debits, credits = _journal_totals(
        purchasing_engine, ids["entity_id"], str(posted.json["journal_id"])
    )
    assert debits[ids["expense"]] == Decimal("1000.0000")
    assert credits[ids["payable"]] == Decimal("1000.0000")


def test_creator_cannot_approve_bill(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    bill_id = _submit_bill(api, ids, creator)
    denied = api.post_json(
        f"{_base(ids)}/bills/{bill_id}/approve",
        {},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "SEPARATION_OF_DUTIES"


def test_bill_post_requires_config(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine, configure_posting=False)
    creator = _login(api, ids["creator"])
    bill_id = _submit_bill(api, ids, creator)
    approver = _login(api, ids["approver"])
    api.post_json(f"{_base(ids)}/bills/{bill_id}/approve", {}, headers=approver)
    blocked = api.post_json(
        f"{_base(ids)}/bills/{bill_id}/post",
        {},
        headers=approver,
        expect_errors=True,
    )
    assert blocked.status_code == 409
    assert blocked.json["error"]["code"] == "PURCHASING_CONFIG_MISSING"
    assert _journal_count(purchasing_engine, ids["entity_id"]) == 0


def test_bill_post_before_approval_rejected(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    creator = _login(api, ids["creator"])
    bill_id = _submit_bill(api, ids, creator)
    approver = _login(api, ids["approver"])
    blocked = api.post_json(
        f"{_base(ids)}/bills/{bill_id}/post",
        {},
        headers=approver,
        expect_errors=True,
    )
    assert blocked.status_code == 409
    assert blocked.json["error"]["code"] == "BILL_STATE"
    assert _journal_count(purchasing_engine, ids["entity_id"]) == 0


def test_duplicate_bill_number_rejected(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    headers = _login(api, ids["creator"])
    number = f"BILL-DUP-{ids['suffix']}"
    api.post_json(f"{_base(ids)}/bills", _bill_payload(ids, number), headers=headers)
    again = api.post_json(
        f"{_base(ids)}/bills",
        _bill_payload(ids, number),
        headers=headers,
        expect_errors=True,
    )
    assert again.status_code == 422


def _debit_note(
    api: TestApp,
    ids: dict[str, str],
    headers: dict[str, str],
    bill_id: str,
    amount: str,
) -> str:
    created = api.post_json(
        f"{_base(ids)}/debit-notes",
        {
            "supplier_id": ids["supplier_id"],
            "number": f"DN-{generate_uuid()[:8]}",
            "issue_date": "2026-07-20",
            "returns_account_id": ids["returns"],
            "bill_id": bill_id,
            "lines": [{"description": "Returned goods", "amount": amount}],
        },
        headers=headers,
    )
    note_id = str(created.json["id"])
    api.post_json(f"{_base(ids)}/debit-notes/{note_id}/submit", {}, headers=headers)
    return note_id


def test_debit_note_reduces_payable_and_enforces_limit(
    purchasing_engine: Engine, api: TestApp
) -> None:
    ids = _seed(purchasing_engine)
    # One client per actor: TestApp keeps a single cookie jar, so logging in as a
    # second user on the same client invalidates the first user's CSRF token.
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])

    bill_id = _submit_bill(api, ids, creator)
    _approve_and_post(approver_api, ids, approver, bill_id)

    note_id = _debit_note(api, ids, creator, bill_id, "200.00")
    approver_api.post_json(f"{_base(ids)}/debit-notes/{note_id}/approve", {}, headers=approver)
    posted = approver_api.post_json(
        f"{_base(ids)}/debit-notes/{note_id}/post", {}, headers=approver
    )
    assert posted.json["status"] == "POSTED"
    debits, credits = _journal_totals(
        purchasing_engine, ids["entity_id"], str(posted.json["journal_id"])
    )
    assert debits[ids["payable"]] == Decimal("200.0000")
    assert credits[ids["returns"]] == Decimal("200.0000")

    too_big = _debit_note(api, ids, creator, bill_id, "900.00")
    approver_api.post_json(f"{_base(ids)}/debit-notes/{too_big}/approve", {}, headers=approver)
    denied = approver_api.post_json(
        f"{_base(ids)}/debit-notes/{too_big}/post",
        {},
        headers=approver,
        expect_errors=True,
    )
    assert denied.status_code == 409
    assert denied.json["error"]["code"] == "DEBIT_LIMIT"


def test_cross_entity_purchasing_denied(purchasing_engine: Engine, api: TestApp) -> None:
    mine = _seed(purchasing_engine)
    other = _seed(purchasing_engine)
    headers = _login(api, mine["creator"])
    denied = api.post_json(
        f"{_base(other)}/suppliers",
        {"name": "Intruder supplier"},
        headers=headers,
        expect_errors=True,
    )
    assert denied.status_code == 403
    assert denied.json["error"]["code"] == "FORBIDDEN"


def test_debit_note_reversal_restores_outstanding(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])

    bill_id = _submit_bill(api, ids, creator)
    _approve_and_post(approver_api, ids, approver, bill_id)

    note_id = _debit_note(api, ids, creator, bill_id, "200.00")
    approver_api.post_json(f"{_base(ids)}/debit-notes/{note_id}/approve", {}, headers=approver)
    posted = approver_api.post_json(
        f"{_base(ids)}/debit-notes/{note_id}/post", {}, headers=approver
    )
    assert posted.json["status"] == "POSTED"
    after_note = api.get(f"{_base(ids)}/bills/{bill_id}/outstanding", headers=creator)
    assert Decimal(str(after_note.json["outstanding"])) == Decimal("800.0000")

    reversed_resp = approver_api.post_json(
        f"{_base(ids)}/debit-notes/{note_id}/reverse",
        {"reason": "issued in error"},
        headers=approver,
    )
    assert reversed_resp.status_code == 200
    assert reversed_resp.json["status"] == "REVERSED"
    assert reversed_resp.json["reversal_journal_id"]
    after_reversal = api.get(f"{_base(ids)}/bills/{bill_id}/outstanding", headers=creator)
    assert Decimal(str(after_reversal.json["outstanding"])) == Decimal("1000.0000")

    again = approver_api.post_json(
        f"{_base(ids)}/debit-notes/{note_id}/reverse",
        {"reason": "again"},
        headers=approver,
        expect_errors=True,
    )
    assert again.status_code == 409


def test_draft_debit_note_cannot_be_reversed(purchasing_engine: Engine, api: TestApp) -> None:
    ids = _seed(purchasing_engine)
    approver_api = TestApp(api.app)
    creator = _login(api, ids["creator"])
    approver = _login(approver_api, ids["approver"])
    bill_id = _submit_bill(api, ids, creator)
    _approve_and_post(approver_api, ids, approver, bill_id)
    note_id = _debit_note(api, ids, creator, bill_id, "100.00")
    denied = api.post_json(
        f"{_base(ids)}/debit-notes/{note_id}/reverse",
        {"reason": "mistake"},
        headers=creator,
        expect_errors=True,
    )
    assert denied.status_code == 409
