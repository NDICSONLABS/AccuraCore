from __future__ import annotations

import os
from collections.abc import Iterator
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
from accura.modules.purchasing.public import (
    AccountingAccountDirectory as PurchasingAccountDirectory,
)
from accura.modules.purchasing.public import (
    OrganizationEntitySettings as PurchasingEntitySettings,
)
from accura.modules.purchasing.public import (
    PurchasingUseCases,
    build_purchasing_use_cases,
)
from accura.platform.database.migrations import prepare_test_database
from accura.platform.database.session import build_session_factory
from accura.platform.numbering import DocumentNumbering
from accura.platform.outbox import Outbox
from accura.shared_kernel.ids import generate_uuid

PASSWORD = "numbering-purchasing-password-123456"


@pytest.fixture(scope="module")
def purchasing_numbering_engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg"):
        pytest.skip("purchasing numbering tests require PostgreSQL")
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


class _Accounts:
    def __init__(self, accounting: AccountingUseCases) -> None:
        self._accounting = accounting

    def account_exists(self, entity_id: str, account_id: str) -> bool:
        return self._accounting.accounts.exists(entity_id, account_id)


def _scaffold(engine: Engine) -> tuple[Session, dict[str, object]]:
    suffix = generate_uuid()[:8]
    factory = build_session_factory(engine)
    session = factory()
    identity = build_identity_use_cases(session)
    org = build_organization_use_cases(session, SqlAlchemyUserDirectory(session))
    creator = identity.manage_users.create(f"pc-{suffix}@example.com", "PC", PASSWORD)
    approver = identity.manage_users.create(f"pa-{suffix}@example.com", "PA", PASSWORD)
    organization = org.manage_organization.create(f"Org {suffix}", creator.id)
    entity = org.manage_entities.create(
        organization.id, "Entity", "CM", "SYCEBNL", "XAF", "Africa/Douala", 1, 1
    )
    accounting = build_accounting_use_cases(
        session,
        AccountingEntityDirectory(_Settings(org)),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )
    payable = accounting.accounts.create(entity.id, "401", "AP", AccountType.LIABILITY)
    expense = accounting.accounts.create(entity.id, "601", "Achats", AccountType.EXPENSE)
    returns = accounting.accounts.create(entity.id, "605", "Retours", AccountType.EXPENSE)
    cash = accounting.accounts.create(entity.id, "521", "Banque", AccountType.ASSET)
    period = accounting.periods.create(
        entity.id, f"P-{suffix}", date(2026, 1, 1), date(2026, 1, 31)
    )
    accounting.periods.open(period.id)
    purchasing = build_purchasing_use_cases(
        session,
        PurchasingEntitySettings(_Settings(org)),
        PurchasingAccountDirectory(_Accounts(accounting)),
        PostJournalOnBehalf(accounting.journals),
        RecordingAuditSink(SqlAlchemyAuditStore(session), None),
        Outbox(session),
    )
    purchasing.posting_config.set_payable(entity.id, payable.id)
    purchasing.posting_config.set_payment_approval(entity.id, False)
    supplier = purchasing.suppliers.create(entity.id, f"Supplier {suffix}")
    return session, {
        "accounting": accounting,
        "purchasing": purchasing,
        "entity_id": entity.id,
        "creator_id": creator.id,
        "approver_id": approver.id,
        "supplier_id": supplier.id,
        "expense_id": expense.id,
        "returns_id": returns.id,
        "cash_id": cash.id,
        "suffix": suffix,
    }


def test_bill_official_number_becomes_journal_reference(
    purchasing_numbering_engine: Engine,
) -> None:
    session, ctx = _scaffold(purchasing_numbering_engine)
    purchasing = ctx["purchasing"]
    accounting = ctx["accounting"]
    assert isinstance(purchasing, PurchasingUseCases)
    assert isinstance(accounting, AccountingUseCases)
    entity_id = str(ctx["entity_id"])
    creator = str(ctx["creator_id"])
    approver = str(ctx["approver_id"])
    suffix = str(ctx["suffix"])

    try:
        DocumentNumbering(session).configure(entity_id, "bill", "BILL")
        bill = purchasing.bills.create_draft(
            entity_id,
            str(ctx["supplier_id"]),
            f"BILL-CALLER-{suffix}",
            date(2026, 1, 10),
            date(2026, 1, 31),
            str(ctx["expense_id"]),
            [{"description": "Goods", "amount": "200"}],
            creator,
        )
        purchasing.bills.submit(entity_id, bill.id, creator)
        purchasing.bills.approve(entity_id, bill.id, approver)
        posted = purchasing.bills.post(session, entity_id, bill.id, creator)

        assert posted.number == f"BILL-CALLER-{suffix}"
        assert posted.official_number == "BILL-2026-000001"
        assert posted.journal_id is not None
        journal = accounting.journals.get(entity_id, posted.journal_id)
        assert journal is not None
        assert journal.reference == "BILL-2026-000001"

        session.commit()
    finally:
        session.close()


def test_debit_note_official_number_becomes_journal_reference(
    purchasing_numbering_engine: Engine,
) -> None:
    session, ctx = _scaffold(purchasing_numbering_engine)
    purchasing = ctx["purchasing"]
    accounting = ctx["accounting"]
    assert isinstance(purchasing, PurchasingUseCases)
    assert isinstance(accounting, AccountingUseCases)
    entity_id = str(ctx["entity_id"])
    creator = str(ctx["creator_id"])
    approver = str(ctx["approver_id"])
    suffix = str(ctx["suffix"])

    try:
        DocumentNumbering(session).configure(entity_id, "debit_note", "DN")
        note = purchasing.debit_notes.create_draft(
            entity_id,
            str(ctx["supplier_id"]),
            f"DN-CALLER-{suffix}",
            date(2026, 1, 12),
            str(ctx["returns_id"]),
            [{"description": "Returned goods", "amount": "40"}],
            creator,
        )
        purchasing.debit_notes.submit(entity_id, note.id, creator)
        purchasing.debit_notes.approve(entity_id, note.id, approver)
        posted = purchasing.debit_notes.post(session, entity_id, note.id, creator)

        assert posted.official_number == "DN-2026-000001"
        assert posted.journal_id is not None
        journal = accounting.journals.get(entity_id, posted.journal_id)
        assert journal is not None
        assert journal.reference == "DN-2026-000001"

        session.commit()
    finally:
        session.close()


def test_payment_official_number_becomes_journal_reference(
    purchasing_numbering_engine: Engine,
) -> None:
    session, ctx = _scaffold(purchasing_numbering_engine)
    purchasing = ctx["purchasing"]
    accounting = ctx["accounting"]
    assert isinstance(purchasing, PurchasingUseCases)
    assert isinstance(accounting, AccountingUseCases)
    entity_id = str(ctx["entity_id"])
    creator = str(ctx["creator_id"])
    suffix = str(ctx["suffix"])

    try:
        DocumentNumbering(session).configure(entity_id, "payment", "PAY")
        payment = purchasing.payments.create_draft(
            entity_id,
            str(ctx["supplier_id"]),
            f"PAY-CALLER-{suffix}",
            date(2026, 1, 15),
            Decimal("150"),
            str(ctx["cash_id"]),
            creator,
        )
        purchasing.payments.submit(entity_id, payment.id, creator)
        purchasing.payments.approve(entity_id, payment.id, creator)
        posted = purchasing.payments.post(session, entity_id, payment.id, creator)

        assert posted.official_number == "PAY-2026-000001"
        assert posted.journal_id is not None
        journal = accounting.journals.get(entity_id, posted.journal_id)
        assert journal is not None
        assert journal.reference == "PAY-2026-000001"

        session.commit()
    finally:
        session.close()
