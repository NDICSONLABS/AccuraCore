from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from accura.modules.accounting.public import (
    AccountingUseCases,
    AccountType,
    PostJournalOnBehalf,
    build_accounting_use_cases,
    ensure_engine_schema,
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
from accura.modules.sales.public import SalesUseCases, build_sales_use_cases
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory
from accura.platform.numbering import DocumentNumbering, assign_official_number
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "numbering-wiring-password-123456"


@pytest.fixture(scope="module")
def wiring_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("numbering wiring tests require PostgreSQL")
    prepare_test_database(url)
    engine = create_engine(url)
    ensure_engine_schema(engine)
    yield engine
    engine.dispose()


class _Settings:
    def __init__(self, org: OrganizationUseCases) -> None:
        self._org = org

    def currency_for(self, entity_id: str) -> str | None:
        return self._org.manage_entities.currency_for(entity_id)

    def approval_required(self, entity_id: str) -> bool:
        return False


class _Accounts:
    def __init__(self, accounting: AccountingUseCases) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        return self._accounting.accounts.exists(entity_id, account_id)


def test_assign_reuses_existing_number() -> None:
    assert (
        assign_official_number(None, "e", "invoice", date(2026, 1, 1), "INV-2026-000007")
        == "INV-2026-000007"
    )


def test_assign_returns_none_without_numbering() -> None:
    assert assign_official_number(None, "e", "invoice", date(2026, 1, 1), None) is None


def _scaffold(engine: Engine) -> tuple[Session, dict[str, object]]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    session = factory()
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    user = identity.manage_users.create(f"nw-{suffix}@example.com", "NW", PASSWORD)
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
    return session, {
        "accounting": accounting,
        "sales": sales,
        "entity_id": entity.id,
        "user_id": user.id,
        "customer_id": customer.id,
        "revenue_id": revenue.id,
        "suffix": suffix,
    }


def test_invoice_official_number_becomes_journal_reference(
    wiring_engine: Engine,
) -> None:
    session, ctx = _scaffold(wiring_engine)
    sales = ctx["sales"]
    accounting = ctx["accounting"]
    assert isinstance(sales, SalesUseCases)
    assert isinstance(accounting, AccountingUseCases)
    entity_id = str(ctx["entity_id"])
    user_id = str(ctx["user_id"])
    suffix = str(ctx["suffix"])

    try:
        DocumentNumbering(session).configure(entity_id, "invoice", "INV")

        invoice = sales.invoices.create_draft(
            entity_id,
            str(ctx["customer_id"]),
            f"CALLER-{suffix}",
            date(2026, 1, 10),
            date(2026, 1, 31),
            str(ctx["revenue_id"]),
            [{"description": "Service", "amount": "100"}],
            user_id,
        )
        sales.invoices.submit(entity_id, invoice.id, user_id)
        sales.invoices.approve(entity_id, invoice.id, user_id)
        posted = sales.invoices.post(session, entity_id, invoice.id, user_id)

        assert posted.number == f"CALLER-{suffix}"
        assert posted.official_number == "INV-2026-000001"
        assert posted.journal_id is not None
        journal = accounting.journals.get(entity_id, posted.journal_id)
        assert journal is not None
        assert journal.reference == "INV-2026-000001"

        second = sales.invoices.create_draft(
            entity_id,
            str(ctx["customer_id"]),
            f"CALLER2-{suffix}",
            date(2026, 1, 11),
            date(2026, 1, 31),
            str(ctx["revenue_id"]),
            [{"description": "Service", "amount": "50"}],
            user_id,
        )
        sales.invoices.submit(entity_id, second.id, user_id)
        sales.invoices.approve(entity_id, second.id, user_id)
        again = sales.invoices.post(session, entity_id, second.id, user_id)
        assert again.official_number == "INV-2026-000002"

        session.commit()
    finally:
        session.close()


def test_unconfigured_entity_keeps_caller_number(wiring_engine: Engine) -> None:
    session, ctx = _scaffold(wiring_engine)
    sales = ctx["sales"]
    accounting = ctx["accounting"]
    assert isinstance(sales, SalesUseCases)
    assert isinstance(accounting, AccountingUseCases)
    entity_id = str(ctx["entity_id"])
    user_id = str(ctx["user_id"])
    suffix = str(ctx["suffix"])

    try:
        invoice = sales.invoices.create_draft(
            entity_id,
            str(ctx["customer_id"]),
            f"PLAIN-{suffix}",
            date(2026, 1, 10),
            date(2026, 1, 31),
            str(ctx["revenue_id"]),
            [{"description": "Service", "amount": "100"}],
            user_id,
        )
        sales.invoices.submit(entity_id, invoice.id, user_id)
        sales.invoices.approve(entity_id, invoice.id, user_id)
        posted = sales.invoices.post(session, entity_id, invoice.id, user_id)

        assert posted.official_number is None
        assert posted.journal_id is not None
        journal = accounting.journals.get(entity_id, posted.journal_id)
        assert journal is not None
        assert journal.reference == f"PLAIN-{suffix}"

        session.commit()
    finally:
        session.close()
