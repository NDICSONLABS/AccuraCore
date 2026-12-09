from __future__ import annotations

from datetime import date

from sqlalchemy import Engine
from webtest import TestApp

from accura.modules.accounting.public import (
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
from accura.modules.sales.public import (
    AccountingAccountDirectory as SalesAccountDirectory,
)
from accura.modules.sales.public import (
    OrganizationEntitySettings as SalesEntitySettings,
)
from accura.modules.sales.public import build_sales_use_cases
from accura.platform.database.session import build_session_factory
from accura.platform.numbering import DocumentNumbering
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "numbering-visibility-password-123456"


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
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


def test_posted_official_number_is_visible_over_http(test_app: TestApp, db_engine: Engine) -> None:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(db_engine)
    session = factory()
    try:
        identity = build_identity_use_cases(session)
        org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
        user = identity.manage_users.create(f"nv-{suffix}@example.com", "NV", PASSWORD)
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
        receivable = accounting.accounts.create(entity.id, "411", "AR", AccountType.ASSET)
        revenue = accounting.accounts.create(entity.id, "701", "Rev", AccountType.INCOME)
        period = accounting.periods.create(
            entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
        )
        accounting.periods.open(period.id)
        sales = build_sales_use_cases(
            session,
            SalesEntitySettings(_Settings(org)),
            SalesAccountDirectory(_Accounts(accounting)),
            PostJournalOnBehalf(accounting.journals),
            RecordingAuditSink(SqlAlchemyAuditStore(session), None),
            Outbox(session),
        )
        sales.posting_config.set_receivable(entity.id, receivable.id)
        customer = sales.customers.create(entity.id, f"Customer {suffix}")
        DocumentNumbering(session).configure(entity.id, "invoice", "INV")
        invoice = sales.invoices.create_draft(
            entity.id,
            customer.id,
            f"CALLER-{suffix}",
            date(2026, 1, 10),
            date(2026, 1, 31),
            revenue.id,
            [{"description": "Service", "amount": "100"}],
            user.id,
        )
        sales.invoices.submit(entity.id, invoice.id, user.id)
        sales.invoices.approve(entity.id, invoice.id, user.id)
        entity_id = entity.id
        invoice_id = invoice.id
        email = user.email
        session.commit()
    finally:
        session.close()

    login = test_app.post_json("/api/v1/auth/login", {"email": email, "password": PASSWORD})
    headers = {"X-CSRF-Token": str(login.json["csrf_token"])}
    base = f"/api/v1/entities/{entity_id}"

    posted = test_app.post_json(f"{base}/invoices/{invoice_id}/post", {}, headers=headers).json
    assert posted["official_number"] == "INV-2026-000001"
    assert posted["status"] == "POSTED"

    listed = test_app.get(f"{base}/invoices", headers=headers).json
    match = [i for i in listed["invoices"] if i["id"] == invoice_id]
    assert len(match) == 1
    assert match[0]["official_number"] == "INV-2026-000001"
    assert match[0]["number"] == f"CALLER-{suffix}"
