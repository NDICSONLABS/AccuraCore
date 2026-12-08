from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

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
from accura.modules.sales.domain.errors import CreditLimitExceededError
from accura.modules.sales.public import (
    AccountingAccountDirectory as SalesAccountDirectory,
)
from accura.modules.sales.public import (
    OrganizationEntitySettings as SalesEntitySettings,
)
from accura.modules.sales.public import SalesUseCases, build_sales_use_cases
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory, session_scope
from accura.platform.numbering import DocumentNumbering
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "numbering-docs-password-123456"


@pytest.fixture(scope="module")
def docs_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("numbering document tests require PostgreSQL")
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


@dataclass(frozen=True)
class _Context:
    accounting: AccountingUseCases
    sales: SalesUseCases
    entity_id: str
    user_id: str
    customer_id: str
    revenue_id: str
    returns_id: str
    cash_id: str
    suffix: str


def _scaffold(session: Session) -> _Context:
    suffix = generate_uuid()[:8]
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    user = identity.manage_users.create(f"nd-{suffix}@example.com", "ND", PASSWORD)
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
    returns = accounting.accounts.create(entity.id, "708", "Returns", AccountType.INCOME)
    cash = accounting.accounts.create(entity.id, "521", "Bank", AccountType.ASSET)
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
    return _Context(
        accounting=accounting,
        sales=sales,
        entity_id=entity.id,
        user_id=user.id,
        customer_id=customer.id,
        revenue_id=revenue.id,
        returns_id=returns.id,
        cash_id=cash.id,
        suffix=suffix,
    )


def test_credit_note_and_receipt_have_independent_sequences(docs_engine: Engine) -> None:
    factory = build_session_factory(docs_engine)
    with session_scope(factory) as s:
        ctx = _scaffold(s)
        numbering = DocumentNumbering(s)
        numbering.configure(ctx.entity_id, "credit_note", "CN")
        numbering.configure(ctx.entity_id, "receipt", "RC")

        note = ctx.sales.credit_notes.create_draft(
            ctx.entity_id,
            ctx.customer_id,
            f"CN-CALLER-{ctx.suffix}",
            date(2026, 1, 12),
            ctx.returns_id,
            [{"description": "Return", "amount": "40"}],
            ctx.user_id,
        )
        ctx.sales.credit_notes.submit(ctx.entity_id, note.id, ctx.user_id)
        ctx.sales.credit_notes.approve(ctx.entity_id, note.id, ctx.user_id)
        posted_note = ctx.sales.credit_notes.post(s, ctx.entity_id, note.id, ctx.user_id)
        assert posted_note.official_number == "CN-2026-000001"
        assert posted_note.number == f"CN-CALLER-{ctx.suffix}"
        assert posted_note.journal_id is not None
        note_journal = ctx.accounting.journals.get(ctx.entity_id, posted_note.journal_id)
        assert note_journal is not None
        assert note_journal.reference == "CN-2026-000001"

        receipt = ctx.sales.receipts.create_draft(
            ctx.entity_id,
            ctx.customer_id,
            f"RC-CALLER-{ctx.suffix}",
            date(2026, 1, 15),
            Decimal("100"),
            ctx.cash_id,
            ctx.user_id,
        )
        posted_receipt = ctx.sales.receipts.post(s, ctx.entity_id, receipt.id, ctx.user_id)
        assert posted_receipt.official_number == "RC-2026-000001"
        assert posted_receipt.journal_id is not None
        receipt_journal = ctx.accounting.journals.get(ctx.entity_id, posted_receipt.journal_id)
        assert receipt_journal is not None
        assert receipt_journal.reference == "RC-2026-000001"


def test_rejected_credit_note_consumes_no_number(docs_engine: Engine) -> None:
    factory = build_session_factory(docs_engine)
    with session_scope(factory) as s:
        ctx = _scaffold(s)
        invoice = ctx.sales.invoices.create_draft(
            ctx.entity_id,
            ctx.customer_id,
            f"INV-{ctx.suffix}",
            date(2026, 1, 10),
            date(2026, 1, 31),
            ctx.revenue_id,
            [{"description": "Service", "amount": "100"}],
            ctx.user_id,
        )
        ctx.sales.invoices.submit(ctx.entity_id, invoice.id, ctx.user_id)
        ctx.sales.invoices.approve(ctx.entity_id, invoice.id, ctx.user_id)
        ctx.sales.invoices.post(s, ctx.entity_id, invoice.id, ctx.user_id)

        DocumentNumbering(s).configure(ctx.entity_id, "credit_note", "CN")

        too_big = ctx.sales.credit_notes.create_draft(
            ctx.entity_id,
            ctx.customer_id,
            f"CN-BIG-{ctx.suffix}",
            date(2026, 1, 12),
            ctx.returns_id,
            [{"description": "Excessive", "amount": "200"}],
            ctx.user_id,
            invoice_id=invoice.id,
        )
        ctx.sales.credit_notes.submit(ctx.entity_id, too_big.id, ctx.user_id)
        ctx.sales.credit_notes.approve(ctx.entity_id, too_big.id, ctx.user_id)
        with pytest.raises(CreditLimitExceededError):
            ctx.sales.credit_notes.post(s, ctx.entity_id, too_big.id, ctx.user_id)

        valid = ctx.sales.credit_notes.create_draft(
            ctx.entity_id,
            ctx.customer_id,
            f"CN-OK-{ctx.suffix}",
            date(2026, 1, 13),
            ctx.returns_id,
            [{"description": "Valid", "amount": "50"}],
            ctx.user_id,
            invoice_id=invoice.id,
        )
        ctx.sales.credit_notes.submit(ctx.entity_id, valid.id, ctx.user_id)
        ctx.sales.credit_notes.approve(ctx.entity_id, valid.id, ctx.user_id)
        posted = ctx.sales.credit_notes.post(s, ctx.entity_id, valid.id, ctx.user_id)
        assert posted.official_number == "CN-2026-000001"
